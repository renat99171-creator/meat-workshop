import streamlit as st
import pandas as pd
from datetime import datetime, timedelta

def render_production(supabase, items, batches, user):
    pa, pr = st.tabs(["🔨 Выпуск продукции", "📜 Рецептуры"])
    recs = supabase.table("recipes").select("*, items(name, unit, shelf_life_days), recipe_ingredients(*, items(name, unit))").execute().data or []

    with pr:
        fin_i = [i for i in items if i["type"] == "finished"]
        raw_i = [i for i in items if i["type"] == "raw"]
        if not fin_i or not raw_i:
            st.warning("Добавьте сырьё и готовую продукцию во вкладке «⚙️ Справочники».")
        else:
            fmap = {f"{i['name']} ({i['unit']})": i for i in fin_i}
            sf = st.selectbox("Готовый продукт", list(fmap.keys()))
            rn = st.text_input("Название рецепта", value="Стандарт (на 10 кг)")
            bo = st.number_input("Базовый выход", min_value=0.1, value=10.0, step=1.0)
            if "ting" not in st.session_state:
                st.session_state.ting = []
            ci1, ci2, ci3 = st.columns([3, 2, 1])
            rmap = {f"{i['name']} ({i['unit']})": i for i in raw_i}
            ii = ci1.selectbox("Сырьё", list(rmap.keys()))
            iq = ci2.number_input("Норма", min_value=0.001, step=0.1, format="%.3f")
            if ci3.button("➕ Добавить"):
                st.session_state.ting.append({"raw_item_id": rmap[ii]["id"], "name": rmap[ii]["name"], "unit": rmap[ii]["unit"], "quantity": iq})
            if st.session_state.ting:
                st.table(pd.DataFrame(st.session_state.ting)[["name", "quantity", "unit"]])
                b1, b2 = st.columns(2)
                if b1.button("💾 Сохранить рецепт", type="primary"):
                    nr = supabase.table("recipes").insert({"finished_item_id": fmap[sf]["id"], "name": rn, "output_quantity": bo}).execute()
                    if nr.data:
                        rid = nr.data[0]["id"]
                        supabase.table("recipe_ingredients").insert([{"recipe_id": rid, "raw_item_id": x["raw_item_id"], "quantity": x["quantity"]} for x in st.session_state.ting]).execute()
                        st.session_state.ting = []
                        st.rerun()
                if b2.button("Очистить"):
                    st.session_state.ting = []
                    st.rerun()
        st.divider()
        for r in recs:
            with st.expander(f"📋 {r['items']['name']} — {r['name']} (Выход: {r['output_quantity']} {r['items']['unit']})"):
                ings = r.get("recipe_ingredients") or []
                if ings:
                    st.table(pd.DataFrame([{"Сырьё": x["items"]["name"], "Норма": x["quantity"], "Ед.": x["items"]["unit"]} for x in ings]))
                if st.button("🗑️ Удалить", key=f"dr_{r['id']}"):
                    supabase.table("recipes").delete().eq("id", r["id"]).execute()
                    st.rerun()

    with pa:
        if not recs:
            st.info("Сначала создайте рецепт во вкладке «📜 Рецептуры».")
        else:
            rmap = {f"{r['items']['name']} ({r['name']})": r for r in recs}
            ro = rmap[st.selectbox("Рецепт", list(rmap.keys()))]
            cb = float(ro["output_quantity"])
            c1, c2 = st.columns(2)
            plq = c1.number_input("План выпуска", min_value=0.1, value=cb, step=1.0)
            fcq = c2.number_input("Фактический выход", min_value=0.1, value=plq, step=0.1)
            rat = plq / cb
            fin_in = {}
            for ing in (ro.get("recipe_ingredients") or []):
                rid = ing["raw_item_id"]
                nq = round(float(ing["quantity"]) * rat, 3)
                av = sum(float(b["current_quantity"]) for b in batches if b["item_id"] == rid)
                fin_in[rid] = st.number_input(f"{ing['items']['name']} (Норма: {nq} | Склад: {av:.3f})", min_value=0.0, value=nq, step=0.05, format="%.3f", key=f"fi_{rid}")
            if st.button("🏭 Выпустить продукцию", type="primary"):
                tc, err, plan = 0.0, None, []
                for rid, need in fin_in.items():
                    if need <= 0:
                        continue
                    ib = [b for b in batches if b["item_id"] == rid]
                    if need > sum(float(b["current_quantity"]) for b in ib) + 0.0001:
                        err = "Недостаточно сырья на складе!"
                        break
                    rem = need
                    for b in ib:
                        if rem <= 0:
                            break
                        tk = min(float(b["current_quantity"]), rem)
                        tc += tk * float(b["cost_price_kzt"])
                        plan.append((b, tk))
                        rem = round(rem - tk, 3)
                if err:
                    st.error(err)
                else:
                    td = datetime.now().date()
                    uc = round(tc / fcq, 2)
                    bn = f"ВЫП-{td.strftime('%d.%m.%Y-%H%M')}"
                    for bo, tk in plan:
                        supabase.table("batches").update({"current_quantity": round(float(bo["current_quantity"]) - tk, 3)}).eq("id", bo["id"]).execute()
                        supabase.table("movements").insert({"movement_type": "production_out", "item_id": bo["item_id"], "batch_id": bo["id"], "quantity": tk, "price_kzt": float(bo["cost_price_kzt"]), "comment": f"[{user['full_name']}] В пр-во {bn}"}).execute()
                    fi = ro["items"]
                    nfb = supabase.table("batches").insert({"item_id": ro["finished_item_id"], "batch_number": bn, "initial_quantity": fcq, "current_quantity": fcq, "cost_price_kzt": uc, "production_date": str(td), "expiry_date": str(td + timedelta(days=int(fi.get("shelf_life_days") or 7)))}).execute()
                    if nfb.data:
                        supabase.table("movements").insert({"movement_type": "production_in", "item_id": ro["finished_item_id"], "batch_id": nfb.data[0]["id"], "quantity": fcq, "price_kzt": uc, "comment": f"[{user['full_name']}] Выпуск {bn}"}).execute()
                    st.success(f"Выпущено {fcq} {fi['unit']}! Себестоимость: {uc:,.2f} ₸/{fi['unit']}.")

def render_sales_and_reports(supabase, batches, cps, user, mode="sales"):
    if mode == "sales":
        sm = st.radio("Категория:", ["🌭 Готовая продукция", "🥩 Сырьё"], horizontal=True)
        tt = "finished" if sm.startswith("🌭") else "raw"
        sb_list = [b for b in batches if (b.get("items") or {}).get("type") == tt]
        custs = [c for c in cps if c["type"] in ("customer", "store")]
        if not sb_list:
            st.info("На складе нет остатков для отгрузки. Сначала оприходуйте сырьё или выпустите продукцию.")
        else:
            with st.form("sale_f", clear_on_submit=True):
                cmap = {"-- Розничный покупатель --": None}
                for c in custs:
                    cmap[f"{c['name']} ({'Точка' if c['type']=='store' else 'Клиент'})"] = c["id"]
                sc = st.selectbox("Покупатель / Точка", list(cmap.keys()))
                fbmap = {f"{b['items']['name']} | {b['batch_number']} | Ост: {b['current_quantity']} {b['items']['unit']} (Себест: {b['cost_price_kzt']} ₸)": b for b in sb_list}
                sfb = st.selectbox("Партия *", list(fbmap.keys()))
                c1, c2 = st.columns(2)
                sq = c1.number_input("Количество *", min_value=0.001, step=1.0, format="%.3f")
                sp = c2.number_input("Цена продажи (₸) *", min_value=0.01, step=100.0, format="%.2f")
                scm = st.text_input("Комментарий / Накладная")
                if st.form_submit_button("💰 Провести отгрузку", type="primary"):
                    bo = fbmap[sfb]
                    cq = float(bo["current_quantity"])
                    if sq > cq + 0.0001:
                        st.error("Больше остатка!")
                    else:
                        supabase.table("batches").update({"current_quantity": round(cq - sq, 3)}).eq("id", bo["id"]).execute()
                        supabase.table("movements").insert({"movement_type": "sale", "item_id": bo["item_id"], "batch_id": bo["id"], "counterparty_id": cmap[sc], "quantity": sq, "price_kzt": sp, "comment": f"[{user['full_name']}] {scm}"}).execute()
                        prof = (sp - float(bo["cost_price_kzt"])) * sq
                        st.success(f"Отгружено на {sq * sp:,.2f} ₸! Прибыль по сделке: {prof:,.2f} ₸.")
    else:
        rv = sum(float(b["current_quantity"]) * float(b["cost_price_kzt"]) for b in batches if (b.get("items") or {}).get("type") == "raw")
        fv = sum(float(b["current_quantity"]) * float(b["cost_price_kzt"]) for b in batches if (b.get("items") or {}).get("type") == "finished")
        m1, m2 = st.columns(2)
        m1.metric("💰 Сырьё на складе", f"{rv:,.2f} ₸")
        m2.metric("🌭 Готовая продукция на складе", f"{fv:,.2f} ₸")
        st.divider()
        cd1, cd2 = st.columns(2)
        dfd = cd1.date_input("С:", value=datetime.now().date() - timedelta(days=30))
        dtd = cd2.date_input("По:", value=datetime.now().date())
        mres = supabase.table("movements").select("*, items(name, unit), batches(cost_price_kzt)").gte("created_at", f"{dfd}T00:00:00").lte("created_at", f"{dtd}T23:59:59").order("created_at", desc=True).execute().data or []

        trev = sum(float(m["quantity"]) * float(m["price_kzt"] or 0) for m in mres if m["movement_type"] == "sale")
        tcogs = sum(float(m["quantity"]) * float((m.get("batches") or {}).get("cost_price_kzt") or 0) for m in mres if m["movement_type"] == "sale")
        two = sum(float(m["quantity"]) * float(m["price_kzt"] or 0) for m in mres if m["movement_type"] == "write_off")
        profit = trev - tcogs - two
        rent = (profit / trev * 100) if trev > 0 else 0.0

        r1, r2, r3, r4 = st.columns(4)
        r1.metric("💵 Выручка", f"{trev:,.2f} ₸")
        r2.metric("🗑️ Списания / Потери", f"{two:,.2f} ₸")
        r3.metric("📈 Прибыль", f"{profit:,.2f} ₸")
