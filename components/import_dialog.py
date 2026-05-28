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
        total_s, total_d, total_u, total_e = 0, 0, 0, 0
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

        for i, sheet in enumerate(selected):
            status_text.info(f"正在导入：{sheet}...")
            s, d, u, e, warns, err_msg = db.batch_import_sheet(xls, sheet, batch_month=batch_month)
            total_s += s
            total_d += d
            total_u += u
            total_e += e
            all_warnings.extend(warns)
            progress.progress((i + 1) / len(selected))

        if all_warnings:
            for w in all_warnings:
                st.warning(w['message'])

        progress.empty()
        status_text.empty()

        removed = 0
        if sync_remove and imported_names:
            removed = db.sync_batch_removals(batch_month, imported_names)

        parts = [f"新增：{total_s}"]
        if total_u:
            parts.append(f"更新：{total_u}")
        parts.append(f"重复跳过：{total_d}")
        parts.append(f"失败：{total_e}")
        if err_msg:
            st.error(f"导入错误：{err_msg}")
        if removed:
            parts.append(f"标记移除：{removed}")
        st.success(f"✅ 导入完成｜{' ｜'.join(parts)}")

        if st.button("✕ 关闭"):
            st.session_state['ws_show_import'] = False
            st.rerun()
