import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from supabase import create_client

st.set_page_config(page_title="Учёт Мясного Цеха (₸)", page_icon="🥩", layout="wide")

url = str(st.secrets["SUPABASE_URL"]).strip()
key = str(st.secrets["SUPABASE_KEY"]).strip()
supabase = create_client(url, key)

# ==========================================
# 1. АВТОРИЗАЦИЯ И РОЛИ
# ==========================================
ROLE_LABELS = {
    "admin": "👑 Руководитель (Полный доступ)",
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
            st.subheader("Вход для сотрудников")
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

top_c1, top_c2 = st.columns([4, 1])
with top_c1:
    st.title("🥩 Учёт Мясного Цеха (₸)")
    st.caption(f"Сотрудник: **{curr_user['full_name']}** | Роль: **{ROLE_LABELS.get(role, role)}**")
with top_c2:
    st.write("")
    if st.button("🚪 Выйти", use_container_width=True):
        st.session_state.user = None
        st.rerun()

# Меню вкладок по ролям
available_tabs = ["📦 Склад и Списание"]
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
tab_map = {name: tabs[idx] for idx, name in enumerate(available_tabs)}

# Загрузка данных
items_data = supabase.table("items").select("*").order("name").execute().data or []
cp_data = supabase.table("counterparties").select("*").order("name").execute().data or []
batches_data = supabase.table("batches").select("*, items(name, unit, category, type)").gt("current_quantity", 0).order("expiry_date").execute().data or []

# ==========================================
# ВКЛАДКА 1: СКЛАД И СПИСАНИЕ
# ==========================================
with tab_map["📦 Склад и Списание"]:
    c_h, c_b = st.columns([4, 1])
    with c_h:
        st.subheader("Текущие остатки на складе")
    with c_b:
        if st.button("🔄 Обновить", use_container_width=True):
            st.rerun()

    sub_raw, sub_fin, sub_wo = st.tabs(["🥩 Сырьё на складе", "🌭 Готовая продукция", "🗑️ Списание / Брак / Возврат"])

    with sub_raw:
        if role == "manager":
            st.info("Остатки сырья скрыты для роли Менеджер.")
        else:
            raw_b = [b for b in batches_data if (b.get("items") or {}).get("type") == "raw"]
            if not raw_b:
                st.info("На складе пока нет сырья.")
            else:
                rows = []
                for b in raw_b:
                    r = {
                        "Наименование": b["items"]["name"],
                        "Категория": b["items"]["category"],
                        "Партия": b["batch_number"],
                        "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}",
                        "Годен до": b["expiry_date"]
                    }
                    if can_see_finance:
                        r["Цена (₸)"] = float(b["cost_price_kzt"])
                        r["Сумма (₸)"] = round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2)
                    rows.append(r)
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with sub_fin:
        fin_b = [b for b in batches_data if (b.get("items") or {}).get("type") == "finished"]
        if not fin_b:
            st.info("На складе пока нет готовой продукции.")
        else:
            rows = []
            for b in fin_b:
                r = {
                    "Продукция": b["items"]["name"],
                    "Категория": b["items"]["category"],
                    "Партия": b["batch_number"],
                    "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}",
                    "Дата выработки": b["production_date"],
                    "Годен до": b["expiry_date"]
                }
                if can_see_finance:
                    r["Себестоимость (₸)"] = float(b["cost_price_kzt"])
                    r["Сумма (₸)"] = round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2)
                rows.append(r)
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with sub_wo:
        if role == "manager":
            st.info("Оформление списаний доступно Руководителю, Бухгалтеру и Технологу.")
        elif not batches_data:
            st.warning("На складе нет активных партий.")
        else:
            with st.form("wo_form", clear_on_submit=True):
                op_type = st.selectbox("Вид операции", ["Списание брака / просрочки", "Возврат на склад от покупателя / точки"])
                b_opts = {
                    f"{b['items']['name']} | Партия: {b['batch_number']} | Ост: {b['current_quantity']} {b['items']['unit']}": b
                    for b in batches_data
                }
                sel_b = st.selectbox("Партия *", list(b_opts.keys()))
                wo_q = st.number_input("Количество *", min_value=0.001, step=0.5, format="%.3f")
                wo_comm = st.text_input("Причина / Комментарий *")

                if st.form_submit_button("Провести операцию", type="primary"):
                    b_obj = b_opts[sel_b]
                    curr_q = float(b_obj["current_quantity"])
                    if op_type.startswith("Списание"):
                        if wo_q > curr_q + 0.0001:
                            st.error(f"Нельзя списать больше остатка ({curr_q})!")
                        else:
                            supabase.table("batches").update({"current_quantity": round(curr_q - wo_q, 3)}).eq("id", b_obj["id"]).execute()
                            supabase.table("movements").insert({
                                "movement_type": "write_off",
                                "item_id": b_obj["item_id"],
                                "batch_id": b_obj["id"],
                                "quantity": wo_q,
                                "price_kzt": float(b_obj["cost_price_kzt"]),
                                "comment": f"[{curr_user['full_name']}] {wo_comm or 'Списание'}"
                            }).execute()
                            st.success("Списание проведено!")
                            st.rerun()
                    else:
                        supabase.table("batches").update({"current_quantity": round(curr_q + wo_q, 3)}).eq("id", b_obj["id"]).execute()
                        supabase.table("movements").insert({
                            "movement_type": "return",
                            "item_id": b_obj["item_id"],
                            "batch_id": b_obj["id"],
                            "quantity": wo_q,
                            "price_kzt": float(b_obj["cost_price_kzt"]),
                            "comment": f"[{curr_user['full_name']}] {wo_comm or 'Возврат'}"
                        }).execute()
                        st.success("Возврат принят на склад!")
                        st.rerun()

# ==========================================
# ВКЛАДКА 2: ПРИХОД СЫРЬЯ
# ==========================================
if "➕ Приход сырья" in tab_map:
    with tab_map["➕ Приход сырья"]:
        st.subheader("Оформление прихода сырья")
        raw_items = [i for i in items_data if i["type"] == "raw"]
        suppliers = [c for c in cp_data if c["type"] == "supplier"]

        if not raw_items:
            st.warning("Сначала добавьте сырьё во вкладке «⚙️ Справочники».")
        else:
            with st.form("purchase_form", clear_on_submit=True):
                sup_map = {"-- Без поставщика --": None}
                for s in suppliers:
                    sup_map[s["name"]] = s["id"]
                sel_sup = st.selectbox("Поставщик", list(sup_map.keys()))

                item_map = {f"{i['name']} [{i['category']}] ({i['unit']})": i for i in raw_items}
                sel_i_lbl = st.selectbox("Сырьё *", list(item_map.keys()))

                c1, c2, c3 = st.columns(3)
                with c1:
                    p_date = st.date_input("Дата прихода", value=datetime.now().date())
                with c2:
                    p_qty = st.number_input("Количество *", min_value=0.001, step=1.0, format="%.3f")
                with c3:
                    p_price = st.number_input("Цена за 1 ед. (₸) *", min_value=0.0, step=100.0, format="%.2f")

                p_batch = st.text_input("Номер партии / накладной (пусто = авто по дате)")

                if st.form_submit_button("💾 Оприходовать на склад", type="primary"):
                    i_obj = item_map[sel_i_lbl]
                    expiry = p_date + timedelta(days=int(i_obj.get("shelf_life_days") or 7))
