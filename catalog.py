import streamlit as st
import pandas as pd

def render_catalog(supabase, items, cps):
    st.subheader("⚙️ Справочники цеха")
    tab_add, tab_edit, tab_cp = st.tabs([
        "➕ Добавить сырьё / продукцию",
        "✏️ Изменить / Удалить позицию",
        "🤝 Поставщики и Клиенты"
    ])

    # 1. ДОБАВЛЕНИЕ СЫРЬЯ, СПЕЦИЙ И ПРОДУКЦИИ
    with tab_add:
        col_form, col_list = st.columns([1, 1.4])
        with col_form:
            st.markdown("#### Новая позиция в справочник")
            with st.form("form_new_item", clear_on_submit=True):
                name = st.text_input("Название *", placeholder="Например: Перец чёрный или Говядина вырезка")
                item_type = st.selectbox("Тип номенклатуры *", ["Сырьё (мясо, специи, оболочка)", "Готовая продукция (колбасы, шашлык, п/ф)"])
                category = st.selectbox("Категория *", [
                    "Мясо", "Сало и шпик", "Специи", "Оболочка",
                    "Маринады и добавки", "Колбасы", "Полуфабрикаты", "Шашлык", "Прочее"
                ])
                unit = st.selectbox("Единица измерения *", ["кг", "шт", "л", "м"])
                shelf = st.number_input("Срок годности (дней) *", min_value=1, value=14)

                if st.form_submit_button("➕ Добавить в справочник", type="primary", use_container_width=True):
                    if not name.strip():
                        st.error("Введите название позиции!")
                    else:
                        t_val = "raw" if item_type.startswith("Сырьё") else "finished"
                        supabase.table("items").insert({
                            "name": name.strip(),
                            "type": t_val,
                            "category": category,
                            "unit": unit,
                            "shelf_life_days": int(shelf)
                        }).execute()
                        st.success(f"Позиция «{name.strip()}» добавлена в справочник!")
                        st.rerun()

        with col_list:
            st.markdown("#### Текущий справочник (используется при приходе и производстве)")
            if not items:
                st.info("Справочник пока пуст. Добавьте первую позицию слева.")
            else:
                df = pd.DataFrame([{
                    "Название": i["name"],
                    "Тип": "🥩 Сырьё" if i["type"] == "raw" else "🌭 Готовая прод.",
                    "Категория": i["category"],
                    "Ед. изм.": i["unit"],
                    "Срок годн. (дн.)": i["shelf_life_days"]
                } for i in items])
                st.dataframe(df, use_container_width=True, hide_index=True)

    # 2. ИЗМЕНЕНИЕ И УДАЛЕНИЕ
    with tab_edit:
        if not items:
            st.info("В справочнике пока нет позиций.")
        else:
            st.markdown("#### Редактирование позиции справочника")
            edit_map = {f"{i['name']} ({'Сырьё' if i['type']=='raw' else 'Готовая прод.'})": i for i in items}
            sel_lbl = st.selectbox("Выберите позицию для изменения", list(edit_map.keys()))
            obj = edit_map[sel_lbl]

            with st.form("form_edit_item"):
                new_name = st.text_input("Название", value=obj["name"])
                cats = ["Мясо", "Сало и шпик", "Специи", "Оболочка", "Маринады и добавки", "Колбасы", "Полуфабрикаты", "Шашлык", "Прочее"]
                new_cat = st.selectbox("Категория", cats, index=cats.index(obj["category"]) if obj["category"] in cats else 0)
                units = ["кг", "шт", "л", "м"]
                new_unit = st.selectbox("Единица измерения", units, index=units.index(obj["unit"]) if obj["unit"] in units else 0)
                new_shelf = st.number_input("Срок годности (дней)", min_value=1, value=int(obj.get("shelf_life_days") or 7))

                c_save, c_del = st.columns(2)
                if c_save.form_submit_button("💾 Сохранить изменения", type="primary", use_container_width=True):
                    supabase.table("items").update({
                        "name": new_name.strip(),
                        "category": new_cat,
                        "unit": new_unit,
                        "shelf_life_days": int(new_shelf)
                    }).eq("id", obj["id"]).execute()
                    st.success("Изменения сохранены!")
                    st.rerun()

                if c_del.form_submit_button("🗑️ Удалить позицию", use_container_width=True):
                    try:
                        supabase.table("items").delete().eq("id", obj["id"]).execute()
                        st.success("Позиция удалена из справочника!")
                        st.rerun()
                    except Exception:
                        st.error("Нельзя удалить: эта позиция уже участвовала в приходах или производстве!")

    # 3. ПОСТАВЩИКИ, ПОКУПАТЕЛИ И ТОРГОВЫЕ ТОЧКИ
    with tab_cp:
        c_left, c_right = st.columns([1, 1.4])
        with c_left:
            st.markdown("#### Добавить поставщика или покупателя")
            with st.form("form_new_cp", clear_on_submit=True):
                cp_name = st.text_input("Название / Имя *", placeholder="Например: ТОО АгроМясо или Точка №1")
                cp_type = st.selectbox("Тип контрагента *", [
                    "Поставщик сырья",
                    "Покупатель (опт / розница)",
                    "Своя торговая точка"
                ])
                cp_phone = st.text_input("Телефон", placeholder="+7 701 ...")

                if st.form_submit_button("➕ Добавить контрагента", type="primary", use_container_width=True):
                    if not cp_name.strip():
                        st.error("Введите название контрагента!")
                    else:
                        t_code = "supplier" if cp_type.startswith("Поставщик") else ("store" if cp_type.startswith("Своя") else "customer")
                        supabase.table("counterparties").insert({
                            "name": cp_name.strip(),
                            "type": t_code,
                            "phone": cp_phone.strip()
                        }).execute()
                        st.success(f"Контрагент «{cp_name.strip()}» добавлен!")
                        st.rerun()

        with c_right:
            st.markdown("#### Список поставщиков, покупателей и точек")
            if not cps:
                st.info("Список пуст.")
            else:
                type_ru = {"supplier": "Поставщик", "customer": "Покупатель", "store": "Торговая точка"}
                st.dataframe(pd.DataFrame([{
                    "Название": c["name"],
                    "Тип": type_ru.get(c["type"], c["type"]),
                    "Телефон": c.get("phone") or "—"
                } for c in cps]), use_container_width=True, hide_index=True)


def render_users(supabase, roles_dict):
    st.subheader("👥 Сотрудники и права доступа")
    users = supabase.table("app_users").select("*").order("created_at").execute().data or []
    u1, u2 = st.columns([1, 1.4])

    with u1:
        st.markdown("#### Добавить или обновить сотрудника")
        with st.form("form_users", clear_on_submit=True):
            full_name = st.text_input("Имя / ФИО *", placeholder="Например: Айгуль (Бухгалтер)")
            username = st.text_input("Логин (латиницей) *", placeholder="aigul")
            password = st.text_input("Пароль *", placeholder="Пароль для входа")
            role = st.selectbox("Роль *", ["accountant", "technologist", "manager", "admin"], format_func=lambda x: roles_dict[x])

            if st.form_submit_button("💾 Сохранить сотрудника", type="primary", use_container_width=True):
                if full_name.strip() and username.strip() and password.strip():
                    supabase.table("app_users").upsert({
                        "username": username.strip(),
                        "password": password.strip(),
                        "full_name": full_name.strip(),
                        "role": role
                    }, on_conflict="username").execute()
                    st.success("Сотрудник сохранён!")
                    st.rerun()
                else:
                    st.error("Заполните все поля!")

    with u2:
        st.markdown("#### Действующие пользователи")
        if users:
            st.dataframe(pd.DataFrame([{
                "Сотрудник": u["full_name"],
                "Логин": u["username"],
                "Пароль": u["password"],
                "Роль": roles_dict.get(u["role"], u["role"])
            } for u in users]), use_container_width=True, hide_index=True)
