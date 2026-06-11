import streamlit as st
import pandas as pd
import os
import glob
from datetime import datetime
from database.db import Database
from database.data import LAST_RESULT_OPTIONS

db = Database()


def render_settings():
    st.title("⚙️ 设置")
    st.markdown("---")

    tab1, tab2, tab3 = st.tabs(["👥 团队成员", "📋 已开发记录（私海）", "💾 数据备份"])

    with tab1:
        render_team_tab()

    with tab2:
        render_protection_tab()

    with tab3:
        render_backup_tab()


def render_team_tab():
    st.markdown("记录团队成员的姓名，导入/新建客户时会自动比对撞客户。")

    members, err = db.get_team_members()
    if err:
        st.error(err)
        return

    # 显示现有成员
    for m in members:
        c1, c2 = st.columns([4, 1])
        with c1:
            st.markdown(f"👤 **{m}**")
        with c2:
            if st.button("移除", key=f"rm_{m}", use_container_width=True):
                db.remove_team_member(m)
                st.rerun()

    # 添加成员
    st.markdown("---")
    with st.form("add_member_form", clear_on_submit=True):
        new_name = st.text_input("新成员姓名", placeholder="输入姓名")
        if st.form_submit_button("➕ 添加", type="primary"):
            if new_name.strip():
                ok, err = db.add_team_member(new_name.strip())
                if ok:
                    st.success(f"已添加 {new_name.strip()}")
                    st.rerun()
                else:
                    st.error(f"添加失败：{err}")
            else:
                st.error("姓名不能为空")


def render_protection_tab():
    st.markdown(
        "记录你或同事**已经开发过的客户线索**，避免重复开发同一家公司。"
        "导入客户时如有匹配，系统会给出温和提醒（不会拦截导入）。"
    )
    st.markdown("**至少填一个字段即可**，不用全填。")

    # 添加新条目
    with st.expander("➕ 新增开发记录", expanded=False):
        with st.form("add_protection_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                coworker = st.selectbox(
                    "开发人 *",
                    options=db.get_team_members()[0] or ["请先在团队成员中添加"],
                )
                company = st.text_input("公司名", placeholder="选填")
                person = st.text_input("联系人", placeholder="选填")
            with col2:
                email = st.text_input("邮箱", placeholder="选填")
                last_result = st.selectbox("开发结果", LAST_RESULT_OPTIONS, index=0)
                notes = st.text_area("备注", placeholder="记录开发情况、价格反馈、联系人信息…")

            submitted = st.form_submit_button("💾 保存", type="primary")
            if submitted:
                if not coworker:
                    st.error("请选择开发人")
                elif not company and not person and not email:
                    st.error("公司名、联系人、邮箱至少填一个")
                else:
                    ok, err = db.add_co_worker_customer(coworker, company, person, email, notes, last_result=last_result)
                    if ok:
                        st.success("已添加")
                        st.rerun()
                    else:
                        st.error(f"失败：{err}")

    # 现有记录
    st.markdown("---")
    st.markdown("**已开发记录**")
    df, err = db.get_co_worker_customers()
    if err:
        st.error(err)
        return

    if df.empty:
        st.info("暂无记录")
        return

    for _, row in df.iterrows():
        parts = [f"👤 **{row['co_worker_name']}**"]
        if row.get('company_name'):
            parts.append(f"🏢 {row['company_name']}")
        if row.get('contact_person'):
            parts.append(f"🧑 {row['contact_person']}")
        if row.get('email'):
            parts.append(f"📧 {row['email']}")

        result_label = str(row.get('last_result', '无回复') or '无回复')
        result_colors = {'无回复': '#94a3b8', '已回复': '#22c55e', '已拒绝': '#ef4444', '样品阶段': '#8b5cf6', '成交': '#16a34a'}

        c1, c2 = st.columns([5, 1])
        with c1:
            st.markdown(" ｜ ".join(parts))
            st.markdown(
                f'<span style="background:{result_colors.get(result_label, "#94a3b8")}22;'
                f'color:{result_colors.get(result_label, "#94a3b8")};'
                f'padding:2px 10px;border-radius:12px;font-size:0.75rem;font-weight:500;'
                f'margin-right:8px;">{result_label}</span>'
                f'<small style="color:#94a3b8;">{row.get("notes", "")}</small>',
                unsafe_allow_html=True,
            )
        with c2:
            if st.button("删除", key=f"del_prot_{row['id']}", use_container_width=True):
                db.delete_co_worker_customer(row['id'])
                st.rerun()

        st.markdown("---", unsafe_allow_html=True)


def render_backup_tab():
    _base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _backup_dir = os.path.join(_base_dir, "assets")
    os.makedirs(_backup_dir, exist_ok=True)

    st.markdown("**备份到服务器（临时存储）**")
    if st.button("📀 手动全量备份", type="primary", use_container_width=False):
        now = datetime.now()
        fname = f"客户备份_{now.strftime('%Y%m%d_%H%M')}.xlsx"
        fpath = os.path.join(_backup_dir, fname)
        ok, err = db.backup_data(fpath)
        if ok:
            st.success(f"✅ 备份成功：{fname}")
            # 清理旧备份
            all_bk = sorted(glob.glob(os.path.join(_backup_dir, "客户备份_*.xlsx")), reverse=True)
            for f in all_bk[5:]:
                try:
                    os.remove(f)
                except Exception:
                    pass
        else:
            st.error(f"❌ 失败：{err}")

    st.markdown("---")
    st.markdown("**下载备份到电脑**")
    backups = sorted(glob.glob(os.path.join(_backup_dir, "客户备份_*.xlsx")), reverse=True)
    if backups:
        sel = st.selectbox("选择备份", [os.path.basename(f) for f in backups])
        fpath = os.path.join(_backup_dir, sel)
        with open(fpath, "rb") as f:
            st.download_button("⬇️ 下载", data=f, file_name=sel,
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    else:
        st.info("暂无备份，请先点击上方备份按钮")

    st.markdown("---")
    st.markdown("**从备份恢复数据**")
    uploaded = st.file_uploader("选择备份文件", type=['xlsx'])
    if uploaded:
        tmp_path = os.path.join(_backup_dir, "_upload_restore.xlsx")
        with open(tmp_path, "wb") as f:
            f.write(uploaded.getbuffer())
        if st.button("🔄 恢复", type="primary"):
            ok, msg = db.restore_data(tmp_path)
            try:
                os.remove(tmp_path)
            except Exception:
                pass
            st.success(f"✅ {msg}" if ok else f"❌ {msg}")
