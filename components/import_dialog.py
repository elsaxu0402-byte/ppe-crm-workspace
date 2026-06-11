import streamlit as st
import pandas as pd
from database.db import Database
from datetime import datetime

db = Database()


def render_import_dialog():
    st.markdown("---")
    st.subheader("📥 Excel 批量导入")

    uploaded_file = st.file_uploader("上传 .xlsx / .xls 文件", type=['xlsx', 'xls'])
    if not uploaded_file:
        if st.button("✕ 关闭"):
            st.session_state['ws_show_import'] = False
            st.rerun()
        return

    try:
        xls = pd.ExcelFile(uploaded_file)
    except Exception as e:
        st.error(f"文件解析失败：{e}")
        return

    sheet_names = xls.sheet_names
    st.info(f"该文件包含 {len(sheet_names)} 个 sheet，请勾选要导入的：")

    choices = {}
    for name in sheet_names:
        is_keyword = any(kw in name for kw in ['关键词', 'keyword', 'KEYWORD'])
        choices[name] = st.checkbox(name, value=not is_keyword)

    selected = [n for n, v in choices.items() if v]
    if not selected:
        st.warning("请至少勾选一个 sheet")
        return

    # 月份选择
    now = datetime.now()
    months = []
    for i in range(6):
        m = now.month - i
        y = now.year
        while m < 1:
            m += 12
            y -= 1
        months.append(f"{y}-{m:02d}")
    batch_month = st.selectbox("📅 这批客户归属月份", months, index=0,
                               help="导入的客户会归入该月份，方便后续按月筛选跟进")

    sync_remove = st.checkbox("☑ 同步删除：将本月表格中已移除的客户标记为「不合适」", value=False,
                               help="勾选后，系统中同月客户但未出现在本次表格中的，会自动标记为不合适")

    if st.button("✅ 开始导入", type="primary"):
        total_s, total_hd, total_ph, total_e = 0, 0, 0, 0
        all_warnings = []

        # 如果启用了同步删除，先收集所有表格里的公司名
        imported_names = set()
        if sync_remove:
            for sheet in selected:
                try:
                    sdf = pd.read_excel(xls, sheet_name=sheet)
                    for col in ['公司', '公司名称', 'company_name']:
                        if col in sdf.columns:
                            for v in sdf[col].dropna():
                                cleaned = str(v).strip().lower()
                                if cleaned:
                                    imported_names.add(cleaned)
                            break
                except Exception:
                    pass

        progress = st.progress(0)
        status_text = st.empty()

        all_imported_ids = []
        for i, sheet in enumerate(selected):
            status_text.info(f"正在导入：{sheet}...")
            s, hd, ph, e, warns, err_msg, ids = db.batch_import_sheet(xls, sheet, batch_month=batch_month)
            total_s += s
            total_hd += hd
            total_ph += ph
            total_e += e
            all_warnings.extend(warns)
            all_imported_ids.extend(ids)
            progress.progress((i + 1) / len(selected))

        # 清除进度
        progress.empty()
        status_text.empty()

        removed = 0
        if sync_remove and imported_names:
            removed = db.sync_batch_removals(batch_month, imported_names)

        # 三段式报告
        st.markdown("---")
        st.markdown("### ✅ 导入完成")

        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("成功导入", total_s)
        with c2:
            st.metric("⛔ 硬重复跳过", total_hd)
        with c3:
            st.metric("📌 私海记录提醒", total_ph)

        if total_e:
            st.error(f"失败：{total_e} 条")
        if err_msg:
            st.error(f"错误信息：{err_msg}")
        if removed:
            st.info(f"同步删除：{removed} 条客户标记为不合适")

        # 详细报告：分类展示
        if all_warnings:
            with st.expander("📋 导入明细", expanded=True):
                hard_dup_msgs = [w for w in all_warnings if w.get('level') == 'danger' and 'customer_id' in w]
                protect_msgs = [w for w in all_warnings if w.get('level') == 'danger' and 'co_worker' in w]
                warn_msgs = [w for w in all_warnings if w.get('level') == 'warning']
                info_msgs = [w for w in all_warnings if w.get('level') == 'info']

                if hard_dup_msgs:
                    st.markdown("**⛔ 硬重复跳过（未导入）**")
                    for w in hard_dup_msgs:
                        st.markdown(f"- 🔴 {w['message']}")
                        if w.get('details'):
                            st.caption(w['details'])

                if protect_msgs:
                    st.markdown("**🔒 私海保护提醒（已标记，未跳过）**")
                    for w in protect_msgs:
                        st.markdown(f"- 🔴 {w['message']}")

                if warn_msgs:
                    st.markdown("**⚠️ 高度疑似（需确认）**")
                    for w in warn_msgs:
                        st.markdown(f"- 🟠 {w['message']}")
                        if w.get('details'):
                            st.caption(w['details'])

                if info_msgs:
                    st.markdown("**📌 私海记录提醒**")
                    for w in info_msgs:
                        st.markdown(f"- 🔵 {w['message']}")

        if all_imported_ids and st.button("↩ 撤销本次导入", type="secondary",
                                           help="删除本次导入的所有客户及关联记录"):
            try:
                conn = db.get_connection()
                cursor = conn.cursor()
                placeholders = ','.join('?' for _ in all_imported_ids)
                cursor.execute(f"DELETE FROM follow_up_timeline WHERE customer_id IN ({placeholders})", all_imported_ids)
                cursor.execute(f"DELETE FROM email_history WHERE customer_id IN ({placeholders})", all_imported_ids)
                cursor.execute(f"DELETE FROM customers WHERE id IN ({placeholders})", all_imported_ids)
                conn.commit()
                conn.close()
                total_s = 0
                st.success(f"已撤销导入，删除 {len(all_imported_ids)} 条客户记录")
                st.session_state['ws_show_import'] = False
                st.rerun()
            except Exception as undo_err:
                st.error(f"撤销失败：{undo_err}")

        if st.button("✕ 关闭"):
            st.session_state['ws_show_import'] = False
            st.rerun()
