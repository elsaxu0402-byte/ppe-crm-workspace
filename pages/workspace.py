import streamlit as st
import pandas as pd
from datetime import date
from database.db import Database

from components.import_dialog import render_import_dialog
from components.customer_form import render_new_customer_form, render_edit_form
from components.customer_detail import render_customer_detail
from components.customer_list import render_customer_list, apply_view_filter

db = Database()


def render_workspace():
    view_names = {
        'focused': '🟢 作战名单', 'all': '📋 全部客户',
        'replied': '💬 已回复', 'sampled': '📦 已寄样',
        'quoted': '💰 已报价', 'closed': '✅ 已成交',
        'collision': '🔒 撞单记录', 'archived': '📁 已归档',
    }
    cur = st.session_state.get('ws_view', 'focused')
    label = view_names.get(cur, '客户工作台')
    st.title(f"👥 {label}")
    st.markdown("---")

    # ── 加载数据 ──
    df, err = db.get_all_customers_with_stats()
    if err:
        st.error(f"数据加载失败：{err}")
        return

    # ── 顶部操作栏 ──
    c1, c2, c3, c4, c5, c6 = st.columns([1.8, 1.2, 1.2, 1, 1, 1])
    with c1:
        search_key = st.text_input("🔍 搜索", placeholder="公司 / 联系人 / 邮箱 / 电话 / 国家 / 产品",
                                   label_visibility="collapsed")
    with c2:
        all_countries = sorted(df['country'].dropna().unique()) if not df.empty else []
        country_filter = st.selectbox("国家", ["全部"] + [c for c in all_countries if c.strip()],
                                      label_visibility="collapsed")
    with c3:
        all_months = sorted(df['batch_month'].dropna().unique(), reverse=True) if not df.empty else []
        months_opt = ["全部"] + [m for m in all_months] + ["未分组"]
        active_month = st.session_state.get('ws_filter_month', '全部')
        month_filter = st.selectbox("月份", months_opt, index=months_opt.index(active_month) if active_month in months_opt else 0,
                                    label_visibility="collapsed", key="month_filter_ws")
        if month_filter != active_month:
            st.session_state['ws_filter_month'] = month_filter
            st.session_state['ws_page'] = 0
            st.rerun()
    with c4:
        if st.button("➕ 新建客户", type="primary", use_container_width=True):
            st.session_state['ws_new_customer'] = True
            st.rerun()
    with c5:
        if st.button("📥 批量导入", use_container_width=True):
            st.session_state['ws_show_import'] = True
            st.rerun()
    with c6:
        is_batch = st.session_state.get('ws_batch_mode', False)
        label = "☑ 批量操作" if not is_batch else "✕ 退出批量"
        if st.button(label, use_container_width=True):
            if is_batch:
                st.session_state['ws_batch_mode'] = False
                st.session_state['ws_batch_ids'] = set()
                st.session_state['_batch_action'] = None
            else:
                st.session_state['ws_batch_mode'] = True
            st.rerun()

    # ── 快捷筛选标签（仅在作战名单/全部客户视图下显示）──
    current_view = st.session_state.get('ws_view', 'focused')
    show_pills = current_view in ('focused', 'all')
    active_tag = st.session_state.get('ws_filter_tag', '全部')
    if show_pills:
        tag_options = ["全部", "A级", "B级", "C级", "初次开发", "已发开发信", "已报价", "样品阶段", "已成交", "逾期"]
        selected = st.pills("筛选", tag_options, selection_mode="single",
                            default=active_tag, key="filter_pills",
                            label_visibility="collapsed")
        if selected and selected != active_tag:
            st.session_state['ws_filter_tag'] = selected
            st.session_state['ws_page'] = 0
            st.rerun()

    # ── 弹窗 / 表单 ──
    if st.session_state.get('ws_show_import', False):
        render_import_dialog()
        return
    if st.session_state.get('ws_new_customer', False):
        render_new_customer_form()
        return
    edit_id = st.session_state.get('ws_edit_id')
    if edit_id:
        edit_customer, err = db.get_customer(edit_id)
        if edit_customer:
            render_edit_form(edit_customer)
            return

    # ── 过滤 ──
    if search_key:
        sk = search_key.lower()
        df = df[
            df['company_name'].str.contains(sk, case=False, na=False) |
            df['contact_person'].str.contains(sk, case=False, na=False) |
            df['email'].str.contains(sk, case=False, na=False) |
            df['phone'].str.contains(sk, case=False, na=False) |
            df['whatsapp'].str.contains(sk, case=False, na=False) |
            df['country'].str.contains(sk, case=False, na=False) |
            df['products'].str.contains(sk, case=False, na=False)
        ]
    if country_filter != "全部":
        df = df[df['country'] == country_filter]
    month_filter = st.session_state.get('ws_filter_month', '全部')
    if month_filter == "未分组":
        df = df[df['batch_month'].isna() | (df['batch_month'] == '')]
    elif month_filter != "全部":
        df = df[df['batch_month'] == month_filter]
    if active_tag != "全部":
        if active_tag in ("A级", "B级", "C级"):
            df = df[df['customer_grade'] == active_tag[0]]
        elif active_tag == "初次开发":
            df = df[df['development_status'] == active_tag]
        elif active_tag == "已发开发信":
            df = df[df['development_status'].str.contains('已发', na=False) &
                     df['development_status'].str.contains('开发信', na=False)]
        elif active_tag == "逾期":
            today = date.today()
            mask = df['follow_up_date'].notna() & (pd.to_datetime(df['follow_up_date']).dt.date < today)
            df = df[mask]
        else:
            df = df[df['development_status'] == active_tag]

    # ── V5.1 视图筛选 ──
    df = apply_view_filter(df)

    # ── 分栏布局 ──
    left_col, right_col = st.columns([0.38, 0.62])
    selected_id = st.session_state.get('ws_selected_id')
    page = st.session_state.get('ws_page', 0)

    # 自动定位到选中客户所在页码
    if selected_id and selected_id in df['id'].values:
        idx = df[df['id'] == selected_id].index[0]
        correct_page = idx // 10
        if page != correct_page:
            page = correct_page
            st.session_state['ws_page'] = page

    with left_col:
        render_customer_list(df, selected_id, page)

    with right_col:
        if not selected_id:
            st.info("👈 请从左侧选择一个客户")
            st.stop()

        customer, err = db.get_customer(selected_id)
        if err or not customer:
            st.error("客户不存在")
            st.stop()

        render_customer_detail(customer)
