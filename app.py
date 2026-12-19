import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from supabase import create_client
from catalog import render_catalog, render_users

st.set_page_config(page_title="Учёт Мясного Цеха (₸)", page_icon="🥩", layout="wide")

url = str(st.secrets["SUPABASE_URL"]).strip()
key = str(st.secrets["SUPABASE_KEY"]).strip()
supabase = create_client(url, key)

ROLES = {
    "admin": "👑 Руководитель",
    "accountant": "📊 Бухгалтер",
    "technologist": "👨‍🍳 Технолог",
    "manager": "💼 Менеджер"
}

if "user" not in st.session_state:
    st.session_state.user = None

if st.session_state.user is None:
    st.title("🥩 Учёт Мясного Цеха (₸) — Вход")
    _, col_c, _ = st.columns([1, 1.5, 1])
    with col_c:
        with st.form("login_form"):
            u_login = st.text_input("Логин")
            u_pass = st.text_input("Пароль", type="password")
            if st.form_submit_button("Войти", type="primary", use_container_width=True):
                res = supabase.table("app_users").select("*").eq("username", u_login.strip()).eq("password", u_pass.strip()).execute()
                if res.data:
                    st.session_state.user = res.data[0]
                    st.rerun()
                else:
                    st.error("Неверный логин или пароль!")
        st.caption("Логины (пароль 1234): admin, buh, tech, manager")
    st.stop()

user = st.session_state.user
role = user["role"]
fin_ok = role in ("admin", "accountant")

c1, c2 = st.columns([4, 1])
c1.title("🥩 Учёт Мясного Цеха (₸)")
c1.caption(f"Сотрудник: **{user['full_name']}** | Роль: **{ROLES.get(role, role)}**")
if c2.button("🚪 Выйти", use_container_width=True):
    st.session_state.user = None
    st.rerun()

nav = ["📦 Склад"]
if role in ("admin", "accountant", "technologist"):
    nav.append("➕ Приход сырья")
if role in ("admin", "technologist"):
    nav.append("🏭 Производство")
if role in ("admin", "accountant", "manager"):
    nav.append("🚚 Реализация")
if role in ("admin", "accountant"):
    nav.append("📊 Отчёты")
nav.append("⚙️ Справочники")
if role == "admin":
    nav.append("👥 Пользователи")

tabs = st.tabs(nav)
tm = {name: tabs[i] for i, name in enumerate(nav)}

items = supabase.table("items").select("*").order("name").execute().data or []
cps = supabase.table("counterparties").select("*").order("name").execute().data or []
batches = supabase.table("batches").select("*, items(name, unit, category, type)").gt("current_quantity", 0).order("expiry_date").execute().data or []

# 1. СКЛАД И СПИСАНИЕ
with tm["📦 Склад"]:
    if st.button("🔄 Обновить остатки"):
        st.rerun()
    t1, t2, t3 = st.tabs(["🥩 Сырьё на складе", "🌭 Готовая продукция", "🗑️ Списание / Возврат"])

    with t1:
        if role == "manager":
            st.info("Скрыто для роли Менеджер.")
        else:
            rb = [b for b in batches if (b.get("items") or {}).get("type") == "raw"]
            if not rb:
                st.info("На складе пока нет сырья.")
            else:
                rows = []
                for b in rb:
                    r = {"Наименование": b["items"]["name"], "Категория": b["items"]["category"], "Партия": b["batch_number"], "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}", "Годен до": b["expiry_date"]}
                    if fin_ok:
                        r["Цена (₸)"] = float(b["cost_price_kzt"])
                        r["Сумма (₸)"] = round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2)
                    rows.append(r)
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with t2:
        fb = [b for b in batches if (b.get("items") or {}).get("type") == "finished"]
        if not fb:
            st.info("На складе пока нет готовой продукции.")
        else:
            rows = []
            for b in fb:
                r = {"Продукция": b["items"]["name"], "Категория": b["items"]["category"], "Партия": b["batch_number"], "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}", "Годен до": b["expiry_date"]}
                if fin_ok:
                    r["Себестоимость (₸)"] = float(b["cost_price_kzt"])
                    r["Сумма (₸)"] = round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2)
                rows.append(r)
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with t3:
        if role == "manager" or not batches:
            st.info("Нет партий или прав для операции.")
        else:
            with st.form("wo_f", clear_on_submit=True):
                op = st.selectbox("Операция", ["Списание брака / просрочки", "Возврат на склад"])
                bo_map = {f"{b['items']['name']} | {b['batch_number']} | Ост: {b['current_quantity']} {b['items']['unit']}": b for b in batches}
                sb = st.selectbox("Партия", list(bo_map.keys()))
                qw = st.number_input("Количество", min_value=0.001, step=0.5, format="%.3f")
                cm = st.text_input("Причина")
                if st.form_submit_button("Провести", type="primary"):
                    bo = bo_map[sb]
                    cq = float(bo["current_quantity"])
                    if op.startswith("Списание") and qw > cq + 0.0001:
                        st.error("Больше остатка!")
                    else:
                        nq = round(cq - qw, 3) if op.startswith("Списание") else round(cq + qw, 3)
                        mt = "write_off" if op.startswith("Списание") else "return"
                        supabase.table("batches").update({"current_quantity": nq}).eq("id", bo["id"]).execute()
                        supabase.table("movements").insert({"movement_type": mt, "item_id": bo["item_id"], "batch_id": bo["id"], "quantity": qw, "price_kzt": float(bo["cost_price_kzt"]), "comment": f"[{user['full_name']}] {cm}"}).execute()
                        st.success("Готово!")
                        st.rerun()

# 2. ПРИХОД СЫРЬЯ (СВЯЗАН СО СПРАВОЧНИКОМ)
if "➕ Приход сырья" in tm:
    with tm["➕ Приход сырья"]:
        st.subheader("Оформление прихода сырья (выбор из справочника)")
        st.caption("💡 Если нужного мяса, специй или поставщика нет в списке — добавьте их во вкладке **«⚙️ Справочники»**.")
        raw_i = [i for i in items if i["type"] == "raw"]
        sups = [c for c in cps if c["type"] == "supplier"]

        if not raw_i:
            st.warning("В справочнике пока нет сырья. Перейдите во вкладку «⚙️ Справочники» и нажмите «➕ Добавить в справочник».")
        else:
            with st.form("p_f", clear_on_submit=True):
                smap = {"-- Без поставщика --": None}
                for s in sups:
                    smap[s["name"]] = s["id"]
                ss = st.selectbox("Поставщик (из справочника)", list(smap.keys()))

                imap = {f"{i['name']} [{i['category']}] ({i['unit']})": i for i in raw_i}
                si = st.selectbox("Сырьё (из справочника) *", list(imap.keys()))

                c1, c2, c3 = st.columns(3)
                pd_d = c1.date_input("Дата прихода", value=datetime.now().date())
                pq = c2.number_input("Количество *", min_value=0.001, step=1.0, format="%.3f")
                pp = c3.number_input("Цена за 1 ед. (₸) *", min_value=0.0, step=100.0, format="%.2f")
                pb = st.text_input("Номер партии / накладной (пусто = авто по дате)")

                if st.form_submit_button("💾 Оприходовать на склад", type="primary"):
                    io = imap[si]
                    exp = pd_d + timedelta(days=int(io.get("shelf_life_days") or 7))
                    ab = pb.strip() if pb.strip() else f"ПР-{pd_d.strftime('%d.%m.%Y')}"
                    rb = supabase.table("batches").insert({
                        "item_id": io["id"], "batch_number": ab, "initial_quantity": pq,
                        "current_quantity": pq, "cost_price_kzt": pp,
                        "production_date": str(pd_d), "expiry_date": str(exp)
                    }).execute()
                    if rb.data:
                        supabase.table("movements").insert({
                            "movement_type": "purchase", "item_id": io["id"],
                            "batch_id": rb.data[0]["id"], "counterparty_id": smap[ss],
                            "quantity": pq, "price_kzt": pp, "comment": f"[{user['full_name']}] Приход {ab}"
                        }).execute()
                        st.success(f"Приход {io['name']} ({pq} {io['unit']}) сохранён!")

# 3. ПРОИЗВОДСТВО
if "🏭 Производство" in tm:
    with tm["🏭 Производство"]:
        pa, pr = st.tabs(["🔨 Выпуск продукции", "📜 Рецептуры (Техкарты)"])
        recs = supabase.table("recipes").select("*, items(name, unit, shelf_life_days), recipe_ingredients(*, items(name, unit))").execute().data or []

        with pr:
            fin_i = [i for i in items if i["type"] == "finished"]
            raw_i = [i for i in items if i["type"] == "raw"]
            if not fin_i or not raw_i:
                st.warning("Добавьте сырьё и готовую продукцию во вкладке «⚙️ Справочники».")
            else:
                fmap = {f"{i['name']} ({i['unit']})": i for i in fin_i}
                sf = st.selectbox("Готовый продукт (из справочника)", list(fmap.keys()))
                rn = st.text_input("Название рецепта", value="Стандарт (на 10 кг)")
                bo = st.number_input("Базовый выход", min_value=0.1, value=10.0, step=1.0)
                if "ting" not in st.session_state:
                    st.session_state.ting = []
                ci1, ci2, ci3 = st.columns([3, 2, 1])
                rmap = {f"{i['name']} ({i['unit']})": i for i in raw_i}
                ii = ci1.selectbox("Сырьё (из справочника)", list(rmap.keys()))
                iq = ci2.number_input("Норма", min_value=0.001, step=0.1, format="%.3f")
                if ci3.button("➕ Добавить"):
