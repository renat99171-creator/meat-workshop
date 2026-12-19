import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from supabase import create_client

st.set_page_config(page_title="Учёт Мясного Цеха (₸)", page_icon="🥩", layout="wide")

url = str(st.secrets["SUPABASE_URL"]).strip()
key = str(st.secrets["SUPABASE_KEY"]).strip()
supabase = create_client(url, key)

ROLE_LABELS = {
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

curr_user = st.session_state.user
role = curr_user["role"]
can_see_finance = role in ("admin", "accountant")

c_top1, c_top2 = st.columns([4, 1])
with c_top1:
    st.title("🥩 Учёт Мясного Цеха (₸)")
    st.caption(f"Сотрудник: **{curr_user['full_name']}** | Роль: **{ROLE_LABELS.get(role, role)}**")
with c_top2:
    if st.button("🚪 Выйти", use_container_width=True):
        st.session_state.user = None
        st.rerun()

available_tabs = ["📦 Склад"]
if role in ("admin", "accountant", "technologist"):
    available_tabs.append("➕ Приход сырья")
if role in ("admin", "technologist"):
    available_tabs.append("🏭 Производство")
if role in ("admin", "accountant", "manager"):
    available_tabs.append("🚚 Реализация")
if role in ("admin", "accountant"):
    available_tabs.append("📊 Отчёты")
available_tabs.append("⚙️ Справочники")
if role == "admin":
    available_tabs.append("👥 Пользователи")

tabs = st.tabs(available_tabs)
tab_map = {name: tabs[i] for i, name in enumerate(available_tabs)}

items_data = supabase.table("items").select("*").order("name").execute().data or []
cp_data = supabase.table("counterparties").select("*").order("name").execute().data or []
batches_data = supabase.table("batches").select("*, items(name, unit, category, type)").gt("current_quantity", 0).order("expiry_date").execute().data or []

# 1. СКЛАД И СПИСАНИЕ
with tab_map["📦 Склад"]:
    if st.button("🔄 Обновить остатки"):
        st.rerun()
    t_raw, t_fin, t_wo = st.tabs(["🥩 Сырьё", "🌭 Готовая продукция", "🗑️ Списание / Возврат"])
    with t_raw:
        if role == "manager":
            st.info("Скрыто для роли Менеджер.")
        else:
            raw_b = [b for b in batches_data if (b.get("items") or {}).get("type") == "raw"]
            if not raw_b:
                st.info("Сырья на складе нет.")
            else:
                rows = []
                for b in raw_b:
                    r = {"Наименование": b["items"]["name"], "Категория": b["items"]["category"], "Партия": b["batch_number"], "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}", "Годен до": b["expiry_date"]}
                    if can_see_finance:
                        r["Цена (₸)"] = float(b["cost_price_kzt"])
                        r["Сумма (₸)"] = round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2)
                    rows.append(r)
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with t_fin:
        fin_b = [b for b in batches_data if (b.get("items") or {}).get("type") == "finished"]
        if not fin_b:
            st.info("Готовой продукции нет.")
        else:
            rows = []
            for b in fin_b:
                r = {"Продукция": b["items"]["name"], "Категория": b["items"]["category"], "Партия": b["batch_number"], "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}", "Годен до": b["expiry_date"]}
                if can_see_finance:
                    r["Себестоимость (₸)"] = float(b["cost_price_kzt"])
                    r["Сумма (₸)"] = round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2)
                rows.append(r)
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with t_wo:
        if role == "manager" or not batches_data:
            st.info("Нет доступных партий или прав для операции.")
        else:
            with st.form("wo_form", clear_on_submit=True):
                op = st.selectbox("Операция", ["Списание брака / просрочки", "Возврат на склад"])
                b_opts = {f"{b['items']['name']} | {b['batch_number']} | Ост: {b['current_quantity']} {b['items']['unit']}": b for b in batches_data}
                sel_b = st.selectbox("Партия", list(b_opts.keys()))
                q_wo = st.number_input("Количество", min_value=0.001, step=0.5, format="%.3f")
                comm_wo = st.text_input("Причина")
                if st.form_submit_button("Провести", type="primary"):
                    bo = b_opts[sel_b]
                    cq = float(bo["current_quantity"])
                    if op.startswith("Списание") and q_wo > cq + 0.0001:
                        st.error("Больше остатка!")
                    else:
                        nq = round(cq - q_wo, 3) if op.startswith("Списание") else round(cq + q_wo, 3)
                        mtype = "write_off" if op.startswith("Списание") else "return"
                        supabase.table("batches").update({"current_quantity": nq}).eq("id", bo["id"]).execute()
                        supabase.table("movements").insert({"movement_type": mtype, "item_id": bo["item_id"], "batch_id": bo["id"], "quantity": q_wo, "price_kzt": float(bo["cost_price_kzt"]), "comment": f"[{curr_user['full_name']}] {comm_wo}"}).execute()
                        st.success("Выполнено!")
                        st.rerun()

# 2. ПРИХОД СЫРЬЯ
if "➕ Приход сырья" in tab_map:
    with tab_map["➕ Приход сырья"]:
        raw_items = [i for i in items_data if i["type"] == "raw"]
        suppliers = [c for c in cp_data if c["type"] == "supplier"]
        if not raw_items:
            st.warning("Добавьте сырьё в разделе «⚙️ Справочники».")
        else:
            with st.form("purch_form", clear_on_submit=True):
                sup_map = {"-- Без поставщика --": None}
                for s in suppliers:
                    sup_map[s["name"]] = s["id"]
                s_sup = st.selectbox("Поставщик", list(sup_map.keys()))
                i_map = {f"{i['name']} [{i['category']}] ({i['unit']})": i for i in raw_items}
                s_itm = st.selectbox("Сырьё *", list(i_map.keys()))
                c1, c2, c3 = st.columns(3)
                p_dt = c1.date_input("Дата", value=datetime.now().date())
                p_qt = c2.number_input("Количество *", min_value=0.001, step=1.0, format="%.3f")
                p_pr = c3.number_input("Цена за ед. (₸) *", min_value=0.0, step=100.0, format="%.2f")
                p_bt = st.text_input("Номер партии (необязательно)")
                if st.form_submit_button("💾 Оприходовать", type="primary"):
                    io = i_map[s_itm]
                    exp = p_dt + timedelta(days=int(io.get("shelf_life_days") or 7))
                    ab = p_bt.strip() if p_bt.strip() else f"ПР-{p_dt.strftime('%d.%m.%Y')}"
                    rb = supabase.table("batches").insert({"item_id": io["id"], "batch_number": ab, "initial_quantity": p_qt, "current_quantity": p_qt, "cost_price_kzt": p_pr, "production_date": str(p_dt), "expiry_date": str(exp)}).execute()
                    if rb.data:
                        supabase.table("movements").insert({"movement_type": "purchase", "item_id": io["id"], "batch_id": rb.data[0]["id"], "counterparty_id": sup_map[s_sup], "quantity": p_qt, "price_kzt": p_pr, "comment": f"[{curr_user['full_name']}] Приход {ab}"}).execute()
                        st.success(f"Приход {io['name']} ({p_qt} {io['unit']}) сохранён!")

# 3. ПРОИЗВОДСТВО
if "🏭 Производство" in tab_map:
    with tab_map["🏭 Производство"]:
        p_act, p_rec = st.tabs(["🔨 Выпуск продукции", "📜 Рецептуры (Техкарты)"])
        recipes = supabase.table("recipes").select("*, items(name, unit, shelf_life_days), recipe_ingredients(*, items(name, unit))").execute().data or []

        with p_rec:
            fin_items = [i for i in items_data if i["type"] == "finished"]
            raw_items = [i for i in items_data if i["type"] == "raw"]
            if not fin_items or not raw_items:
                st.warning("Добавьте сырьё и готовую продукцию в Справочниках.")
            else:
                f_map = {f"{i['name']} ({i['unit']})": i for i in fin_items}
                sel_f = st.selectbox("Готовый продукт", list(f_map.keys()))
                r_name = st.text_input("Название рецепта", value="Стандарт (на 10 кг)")
                b_out = st.number_input("Базовый выход (кг/шт)", min_value=0.1, value=10.0, step=1.0)
                if "t_ing" not in st.session_state:
                    st.session_state.t_ing = []
                ci1, ci2, ci3 = st.columns([3, 2, 1])
                r_map = {f"{i['name']} ({i['unit']})": i for i in raw_items}
                ing_i = ci1.selectbox("Сырьё в состав", list(r_map.keys()))
                ing_q = ci2.number_input("Норма", min_value=0.001, step=0.1, format="%.3f")
                if ci3.button("➕ В состав"):
                    st.session_state.t_ing.append({"raw_item_id": r_map[ing_i]["id"], "name": r_map[ing_i]["name"], "unit": r_map[ing_i]["unit"], "quantity": ing_q})
                if st.session_state.t_ing:
