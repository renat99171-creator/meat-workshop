import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from supabase import create_client

st.set_page_config(page_title="Учёт Мясного Цеха (₸)", page_icon="🥩", layout="wide")

url = str(st.secrets["SUPABASE_URL"]).strip()
key = str(st.secrets["SUPABASE_KEY"]).strip()
supabase = create_client(url, key)

st.title("🥩 Учёт Мясного Цеха (₸)")

# Навигация по всем 5 модулям + Справочники
tabs = st.tabs([
    "📦 Склад и Списание",
    "➕ Приход сырья",
    "🏭 Производство",
    "🚚 Реализация",
    "📊 Отчёты",
    "⚙️ Справочники"
])

# Загрузка общих справочников
items_data = supabase.table("items").select("*").order("name").execute().data or []
cp_data = supabase.table("counterparties").select("*").order("name").execute().data or []
batches_data = supabase.table("batches").select("*, items(name, unit, category, type)").gt("current_quantity", 0).order("expiry_date").execute().data or []

# ==========================================
# 1. СКЛАД ГОТОВОЙ ПРОДУКЦИИ И СЫРЬЯ + СПИСАНИЕ
# ==========================================
with tabs[0]:
    col_head, col_btn = st.columns([4, 1])
    with col_head:
        st.subheader("Текущие остатки на складе по партиям")
    with col_btn:
        if st.button("🔄 Обновить", use_container_width=True):
            st.rerun()

    sub_raw, sub_fin, sub_writeoff = st.tabs(["🥩 Остатки сырья", "🌭 Остатки готовой продукции", "🗑️ Списание / Брак / Возврат"])

    with sub_raw:
        raw_batches = [b for b in batches_data if (b.get("items") or {}).get("type") == "raw"]
        if not raw_batches:
            st.info("На складе нет сырья.")
        else:
            df_raw = pd.DataFrame([{
                "Наименование": b["items"]["name"],
                "Категория": b["items"]["category"],
                "Партия": b["batch_number"],
                "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}",
                "Цена (₸)": float(b["cost_price_kzt"]),
                "Сумма (₸)": round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2),
                "Годен до": b["expiry_date"]
            } for b in raw_batches])
            st.dataframe(df_raw, use_container_width=True, hide_index=True)

    with sub_fin:
        fin_batches = [b for b in batches_data if (b.get("items") or {}).get("type") == "finished"]
        if not fin_batches:
            st.info("На складе пока нет готовой продукции.")
        else:
            df_fin = pd.DataFrame([{
                "Продукция": b["items"]["name"],
                "Категория": b["items"]["category"],
                "Партия": b["batch_number"],
                "Остаток": f"{float(b['current_quantity']):.3f} {b['items']['unit']}",
                "Себестоимость (₸)": float(b["cost_price_kzt"]),
                "Сумма (₸)": round(float(b["current_quantity"]) * float(b["cost_price_kzt"]), 2),
                "Дата выработки": b["production_date"],
                "Годен до": b["expiry_date"]
            } for b in fin_batches])
            st.dataframe(df_fin, use_container_width=True, hide_index=True)

    with sub_writeoff:
        st.markdown("#### Оформление списания (брак, просрочка, усушка) или возврата")
        if not batches_data:
            st.warning("Нет активных партий на складе.")
        else:
            with st.form("writeoff_form", clear_on_submit=True):
                op_type = st.selectbox("Тип операции", ["Списание брака / просрочки", "Возврат от покупателя / точки (на склад)"])
                batch_opts = {
                    f"{b['items']['name']} | Партия: {b['batch_number']} | Ост: {b['current_quantity']} {b['items']['unit']} (до {b['expiry_date']})": b
                    for b in batches_data
                }
                sel_batch_lbl = st.selectbox("Выберите партию *", list(batch_opts.keys()))
                wo_qty = st.number_input("Количество *", min_value=0.001, step=0.5, format="%.3f")
                wo_comment = st.text_input("Причина / Комментарий *", placeholder="Например: Истёк срок годности или возврат с Точки 1")

                if st.form_submit_button("Провести операцию", type="primary"):
                    b_obj = batch_opts[sel_batch_lbl]
                    curr_q = float(b_obj["current_quantity"])

                    if op_type.startswith("Списание"):
                        if wo_qty > curr_q:
                            st.error(f"Нельзя списать больше остатка ({curr_q})!")
                        else:
                            new_q = round(curr_q - wo_qty, 3)
                            supabase.table("batches").update({"current_quantity": new_q}).eq("id", b_obj["id"]).execute()
                            supabase.table("movements").insert({
                                "movement_type": "write_off",
                                "item_id": b_obj["item_id"],
                                "batch_id": b_obj["id"],
                                "quantity": wo_qty,
                                "price_kzt": float(b_obj["cost_price_kzt"]),
                                "comment": wo_comment or "Списание"
                            }).execute()
                            st.success("Списание проведено! Остаток уменьшен.")
                            st.rerun()
                    else:
                        new_q = round(curr_q + wo_qty, 3)
                        supabase.table("batches").update({"current_quantity": new_q}).eq("id", b_obj["id"]).execute()
                        supabase.table("movements").insert({
                            "movement_type": "return",
                            "item_id": b_obj["item_id"],
                            "batch_id": b_obj["id"],
                            "quantity": wo_qty,
                            "price_kzt": float(b_obj["cost_price_kzt"]),
                            "comment": wo_comment or "Возврат на склад"
                        }).execute()
                        st.success("Возврат оприходован на склад!")
                        st.rerun()

# ==========================================
# 2. ПРИХОД СЫРЬЯ
# ==========================================
with tabs[1]:
    st.subheader("Приход сырья на склад")
    raw_items = [i for i in items_data if i["type"] == "raw"]
    suppliers = [c for c in cp_data if c["type"] == "supplier"]

    if not raw_items:
        st.warning("Добавьте сырьё во вкладке «⚙️ Справочники».")
    else:
        with st.form("purchase_form", clear_on_submit=True):
            sup_map = {"-- Без поставщика --": None}
            for s in suppliers:
                sup_map[s["name"]] = s["id"]
            sel_sup = st.selectbox("Поставщик", list(sup_map.keys()))

            item_map = {f"{i['name']} [{i['category']}] ({i['unit']})": i for i in raw_items}
            sel_item_lbl = st.selectbox("Сырьё *", list(item_map.keys()))

            c1, c2, c3 = st.columns(3)
            with c1:
                p_date = st.date_input("Дата прихода", value=datetime.now().date())
            with c2:
                p_qty = st.number_input("Количество (кг/шт/м) *", min_value=0.001, step=1.0, format="%.3f")
            with c3:
                p_price = st.number_input("Цена закупки за ед. (₸) *", min_value=0.01, step=100.0, format="%.2f")

            p_batch = st.text_input("Номер партии / накладной (пусто = авто по дате)")

            if st.form_submit_button("💾 Оприходовать сырьё", type="primary"):
                i_obj = item_map[sel_item_lbl]
                expiry = p_date + timedelta(days=int(i_obj.get("shelf_life_days") or 7))
                auto_b = p_batch.strip() if p_batch.strip() else f"ПР-{p_date.strftime('%d.%m.%Y')}"

                res_b = supabase.table("batches").insert({
                    "item_id": i_obj["id"],
                    "batch_number": auto_b,
                    "initial_quantity": p_qty,
                    "current_quantity": p_qty,
                    "cost_price_kzt": p_price,
                    "production_date": str(p_date),
                    "expiry_date": str(expiry)
                }).execute()

                if res_b.data:
                    supabase.table("movements").insert({
                        "movement_type": "purchase",
                        "item_id": i_obj["id"],
                        "batch_id": res_b.data[0]["id"],
                        "counterparty_id": sup_map[sel_sup],
                        "quantity": p_qty,
                        "price_kzt": p_price,
                        "comment": f"Приход {auto_b}"
                    }).execute()
                    st.success(f"Приход оформлен! {i_obj['name']} — {p_qty} {i_obj['unit']} на сумму {p_qty * p_price:,.2f} ₸.")

# ==========================================
# 3. ПРОИЗВОДСТВО И ТЕХКАРТЫ
# ==========================================
with tabs[2]:
    st.subheader("Производство и технологические карты")
    prod_act, prod_rec = st.tabs(["🔨 Выпуск продукции (Акт производства)", "📜 Технологические карты (Рецепты)"])

    recipes_data = supabase.table("recipes").select("*, items(name, unit, shelf_life_days), recipe_ingredients(*, items(name, unit))").execute().data or []

    # --- СОЗДАНИЕ РЕЦЕПТА ---
    with prod_rec:
        st.markdown("#### Создать новую технологическую карту")
        fin_items = [i for i in items_data if i["type"] == "finished"]
        raw_items = [i for i in items_data if i["type"] == "raw"]

        if not fin_items or not raw_items:
            st.warning("Сначала добавьте сырьё и готовую продукцию в разделе «⚙️ Справочники».")
        else:
            fin_map = {f"{i['name']} ({i['unit']})": i for i in fin_items}
            sel_fin = st.selectbox("Готовое изделие *", list(fin_map.keys()), key="rec_fin")
            rec_name = st.text_input("Название рецептуры *", value="Стандартный рецепт (на 10 кг)")
            base_out = st.number_input("Базовый выход готовой продукции (кг/шт) *", min_value=0.1, value=10.0, step=1.0)

