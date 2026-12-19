import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from supabase import create_client

# Настройка страницы
st.set_page_config(page_title="Учёт Мясного Цеха (₸)", page_icon="🥩", layout="wide")

# Подключение к вашей базе Supabase (ключи добавим в настройках сервера на Шаге 3)
@st.cache_resource
def init_connection():
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)

supabase = init_connection()

st.title("🥩 Учёт Мясного Цеха (₸)")

# Меню вкладок
tab1, tab2, tab3 = st.tabs(["📦 Остатки на складе", "➕ Приход сырья", "📋 Справочник"])

# --- ВКЛАДКА 1: ОСТАТКИ НА СКЛАДЕ ---
with tab1:
    st.subheader("Текущие остатки по партиям")
    if st.button("🔄 Обновить данные"):
        st.rerun()

    batches_res = supabase.table("batches").select("*, items(name, unit, category, type)").gt("current_quantity", 0).order("expiry_date").execute()
    batches = batches_res.data

    if not batches:
        st.info("На складе пока пусто. Перейдите во вкладку «➕ Приход сырья», чтобы внести первую поставку.")
    else:
        rows = []
        for b in batches:
            item_info = b.get("items") or {}
            qty = float(b["current_quantity"])
            price = float(b["cost_price_kzt"])
            rows.append({
                "Наименование": item_info.get("name", ""),
                "Категория": item_info.get("category", ""),
                "Партия": b["batch_number"],
                "Остаток": f"{qty} {item_info.get('unit', 'кг')}",
                "Цена за ед. (₸)": price,
                "Сумма (₸)": round(qty * price, 2),
                "Годен до": b["expiry_date"]
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)

# --- ВКЛАДКА 2: ПРИХОД СЫРЬЯ ---
with tab2:
    st.subheader("Оформление прихода сырья")
    
    items_res = supabase.table("items").select("*").eq("type", "raw").order("name").execute()
    raw_items = items_res.data
    
    suppliers_res = supabase.table("counterparties").select("*").eq("type", "supplier").execute()
    suppliers = suppliers_res.data

    if not raw_items:
        st.warning("В справочнике нет сырья.")
    else:
        with st.form("purchase_form", clear_on_submit=True):
            supplier_names = {"Без поставщика": None}
            for s in suppliers:
                supplier_names[s["name"]] = s["id"]
            selected_sup_name = st.selectbox("Поставщик", list(supplier_names.keys()))

            item_options = {f"{i['name']} ({i['unit']})": i for i in raw_items}
            selected_item_label = st.selectbox("Сырьё *", list(item_options.keys()))

            col1, col2 = st.columns(2)
            with col1:
                quantity = st.number_input("Количество (кг/шт/м) *", min_value=0.001, step=1.0, format="%.3f")
            with col2:
                price = st.number_input("Цена за 1 ед. (₸) *", min_value=0.01, step=100.0, format="%.2f")

            batch_number = st.text_input("Номер партии (оставьте пустым для авто-номера по дате)")
            
            submitted = st.form_submit_button("💾 Сохранить приход на склад", type="primary")

            if submitted:
                item_obj = item_options[selected_item_label]
                today = datetime.now().date()
                expiry = today + timedelta(days=int(item_obj.get("shelf_life_days") or 7))
                auto_batch = batch_number.strip() if batch_number.strip() else f"ПР-{today.strftime('%d.%m.%Y')}"

                # 1. Создаём партию
                new_batch = supabase.table("batches").insert({
                    "item_id": item_obj["id"],
                    "batch_number": auto_batch,
                    "initial_quantity": quantity,
                    "current_quantity": quantity,
                    "cost_price_kzt": price,
                    "production_date": str(today),
                    "expiry_date": str(expiry)
                }).execute()

                # 2. Записываем в журнал движений
                if new_batch.data:
                    supabase.table("movements").insert({
                        "movement_type": "purchase",
                        "item_id": item_obj["id"],
                        "batch_id": new_batch.data[0]["id"],
                        "counterparty_id": supplier_names[selected_sup_name],
                        "quantity": quantity,
                        "price_kzt": price,
                        "comment": f"Приход партии {auto_batch}"
                    }).execute()

                st.success(f"Приход оформлен! Партия {auto_batch} на сумму {quantity * price:,.2f} ₸ добавлена на склад.")

# --- ВКЛАДКА 3: СПРАВОЧНИК ---
with tab3:
    st.subheader("Номенклатура (Сырьё и Готовая продукция)")
    all_items_res = supabase.table("items").select("*").order("type", desc=True).order("name").execute()
    if all_items_res.data:
        df_items = pd.DataFrame([
            {
                "Название": i["name"],
                "Тип": "Сырьё" if i["type"] == "raw" else "Готовая продукция",
                "Категория": i["category"],
                "Ед. изм.": i["unit"],
                "Срок годности (дн.)": i["shelf_life_days"]
            }
            for i in all_items_res.data
        ])
        st.dataframe(df_items, use_container_width=True, hide_index=True)
