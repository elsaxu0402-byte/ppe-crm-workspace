import streamlit as st
import pandas as pd
import html
from datetime import datetime, date, timedelta
from database.db import Database
from database.utils import flag_emoji

db = Database()


def render_home_page():
    st.markdown("""
    <div style="margin-bottom:0.5rem;">
        <span style="font-size:1.5rem;font-weight:700;color:#1e293b;">📊 PPE客户开发工作区</span>
        <span style="color:#94a3b8;font-size:0.85rem;margin-left:12px;">今天谁该跟进了？</span>
    </div>
    """, unsafe_allow_html=True)

    df, err = db.get_all_customers_with_stats()
    if err:
        st.error("数据加载失败")
        return

    today = date.today()

    # =========================================================
    # V5.2: 开发漏斗指标
    # =========================================================
    funnel = db.get_monthly_funnel_stats()

    mc1, mc2, mc3, mc4 = st.columns(4)
    with mc1:
        st.markdown(
            '<div class="metric-card"><div class="label">📊 本月开发</div>'
            f'<div class="value">{funnel["monthly_new"]}</div>'
            f'<div class="sub">作战名单 {funnel["focused_count"]} · 总客户 {funnel["total_all"]}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with mc2:
        st.markdown(
            '<div class="metric-card"><div class="label">💬 已回复</div>'
            f'<div class="value">{funnel["replied"]}</div>'
            f'<div class="sub">回复率 {funnel["reply_rate"]}%</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with mc3:
        st.markdown(
            '<div class="metric-card"><div class="label">💰 报价 / 📦 样品</div>'
            f'<div class="value" style="font-size:1.3rem;">{funnel["quoted"]} / {funnel["sampled"]}</div>'
            f'<div class="sub">报价率 {funnel["quote_rate"]}% · 样品率 {funnel["sample_rate"]}%</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with mc4:
        closed_color = "#16a34a" if funnel["closed"] > 0 else "#1e293b"
        st.markdown(
            '<div class="metric-card"><div class="label">✅ 已成交</div>'
            f'<div class="value" style="color:{closed_color};">{funnel["closed"]}</div>'
            '<div class="sub">成交客户</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    # 指标下方的快捷跳转行
    btn1, btn2, btn3, btn4, btn5, btn6 = st.columns(6)
    with btn1:
        if st.button("🎯 作战名单", key="nav_funnel_focused", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.session_state['ws_view'] = 'focused'
            st.rerun()
    with btn2:
        if st.button("💬 已回复", key="nav_funnel_replied", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.session_state['ws_view'] = 'replied'
            st.rerun()
    with btn3:
        if st.button("💰 报价", key="nav_funnel_quoted", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.session_state['ws_view'] = 'quoted'
            st.rerun()
    with btn4:
        if st.button("📦 样品", key="nav_funnel_sampled", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.session_state['ws_view'] = 'sampled'
            st.rerun()
    with btn5:
        if st.button("✅ 成交", key="nav_funnel_closed", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.session_state['ws_view'] = 'closed'
            st.rerun()
    with btn6:
        if st.button("📋 全部", key="nav_funnel_all", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.session_state['ws_view'] = 'all'
            st.rerun()

    st.markdown('<div style="height:0.4rem;"></div>', unsafe_allow_html=True)

    # ── 漏斗进度条（等宽）──
    if funnel["focused_count"] > 0:
        stages_funnel = [
            ("📊 开发", funnel["focused_count"], "#3b82f6"),
            ("💬 回复", funnel["replied"], "#22c55e"),
            ("💰 报价", funnel["quoted"], "#f59e0b"),
            ("📦 样品", funnel["sampled"], "#8b5cf6"),
            ("✅ 成交", funnel["closed"], "#16a34a"),
        ]
        funnel_html = '<div style="display:flex;gap:4px;margin:6px 0 10px 0;">'
        for label, val, color in stages_funnel:
            funnel_html += (
                f'<div style="flex:1;text-align:center;'
                f'background:{color}22;border-radius:6px;padding:8px 2px;'
                f'border:1px solid {color}44;min-width:0;">'
                f'<div style="font-size:0.82rem;color:{color};font-weight:700;">{val}</div>'
                f'<div style="font-size:0.65rem;color:#475569;font-weight:500;">{label}</div>'
                f'</div>'
            )
        funnel_html += '</div>'
        st.markdown(funnel_html, unsafe_allow_html=True)

    st.markdown('<div style="height:0.6rem;"></div>', unsafe_allow_html=True)

    # =========================================================
    # 🌍 Global Sales Timing Engine
    # =========================================================
    holidays = db.get_upcoming_holidays(days=14)
    if holidays:
        st.markdown(
            '<div class="section-header">'
            '<span style="font-size:1.1rem;">🌍</span>'
            '<span class="title">Global Sales Timing Engine</span>'
            f'<span class="badge" style="background:#f0f9ff;color:#0369a1;">{len(holidays)}</span>'
            '</div>',
            unsafe_allow_html=True,
        )

        # 影响等级图标
        impact_badge = {
            "high": '<span style="background:#fef2f2;color:#dc2626;font-size:0.65rem;padding:1px 6px;border-radius:4px;margin-left:6px;">一级</span>',
            "medium": '<span style="background:#fffbeb;color:#d97706;font-size:0.65rem;padding:1px 6px;border-radius:4px;margin-left:6px;">二级</span>',
            "low": '<span style="background:#f0fdf4;color:#16a34a;font-size:0.65rem;padding:1px 6px;border-radius:4px;margin-left:6px;">三级</span>',
        }

        fixed_holidays = [h for h in holidays if h['date'] is not None]
        variable_holidays = [h for h in holidays if h['date'] is None]

        # ── 固定日期节日 ──
        for h in fixed_holidays:
            date_str = h['date'].strftime('%m/%d %a')
            border_color = "#ef4444" if h['type'] == "avoid" else "#22c55e" if h['type'] == "greeting" else "#f59e0b"
            badge = impact_badge.get(h['impact_level'], "")
            if h['affected_customers'] > 0:
                st.markdown(
                    f'<div style="background:#f8fafc;padding:0.6rem 0.8rem;border-radius:8px;'
                    f'border-left:4px solid {border_color};'
                    f'margin-bottom:6px;font-size:0.85rem;">'
                    f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                    f'<strong>{date_str}</strong> <strong>{h["name"]}{badge}</strong>'
                    f'<span style="color:{border_color};font-weight:600;">'
                    f'影响 {h["affected_customers"]} 家 {h["affected_flags"]}</span>'
                    f'</div>'
                    f'<div style="margin-top:4px;color:#64748b;font-size:0.8rem;">{h["impact"]}</div>'
                    f'<div style="margin-top:4px;display:flex;gap:12px;font-size:0.8rem;">'
                    f'<span style="color:#dc2626;">❌ {h["avoid_actions"] or "无特殊"}</span>'
                    f'<span style="color:#16a34a;">✔ {h["ok_actions"] or "无特殊"}</span>'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div style="background:#f8fafc;padding:0.4rem 0.8rem;border-radius:6px;'
                    f'border-left:4px solid #e2e8f0;'
                    f'margin-bottom:2px;font-size:0.82rem;color:#94a3b8;">'
                    f'<strong>{date_str}</strong> {h["name"]}{badge}'
                    f'<span style="color:#94a3b8;margin-left:8px;">（当前暂无受影响客户）</span>'
                    f'<br><span style="font-size:0.78rem;">{h["impact"]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        # ── 浮动日期节日（当月/次月提醒）──
        if variable_holidays:
            st.markdown(
                '<div style="margin:10px 0 4px 0;font-size:0.78rem;color:#64748b;'
                'font-weight:600;">📌 近期浮动节日提醒</div>',
                unsafe_allow_html=True,
            )
            for h in variable_holidays:
                badge = impact_badge.get(h['impact_level'], "")
                st.markdown(
                    f'<div style="background:#fefce8;padding:0.5rem 0.8rem;border-radius:8px;'
                    f'border-left:4px solid #eab308;margin-bottom:4px;font-size:0.82rem;">'
                    f'<strong>{h["name"]}{badge}</strong>'
                    f'<span style="color:#64748b;margin-left:8px;">{h["affected_flags"]}</span>'
                    f'<br><span style="color:#854d0e;font-size:0.78rem;">{h["impact"]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    st.markdown('<div style="height:0.6rem;"></div>', unsafe_allow_html=True)

    # =========================================================
    # 🔥 今日优先客户（Top 10）
    # =========================================================
    priority = db.get_today_priority_customers(limit=10)
    if priority:
        st.markdown(
            '<div class="section-header">'
            '<span style="font-size:1.1rem;">🔥</span>'
            '<span class="title">今日优先客户</span>'
            f'<span class="badge" style="background:#fef2f2;color:#dc2626;">Top {len(priority)}</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        for i, p in enumerate(priority, 1):
            is_hot = "HOT" in p['state']
            is_warm = "WARM" in p['state']
            bg = "#fef2f2" if is_hot else "#fffbeb" if is_warm else "#f8fafc"
            border = "#fca5a5" if is_hot else "#fde68a" if is_warm else "#eef1f5"
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;align-items:center;'
                f'background:{bg};padding:0.5rem 0.8rem;border-radius:8px;margin-bottom:2px;font-size:0.85rem;'
                f'border:1px solid {border};">'
                f'<span><strong>{p["state"]} {p["flag"]} {p["company_name"]}</strong>'
                f'<span style="color:#64748b;margin-left:8px;">{p["reply_status"]}</span>'
                f'<span style="color:#64748b;margin-left:6px;">{p["grade"]}级</span></span>'
                f'<span style="color:#475569;">{p["local_time"]} {p["work_status"]}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if p.get('reference'):
                st.markdown(
                    f'<div style="margin:-2px 0 6px 8px;font-size:0.78rem;color:#94a3b8;">'
                    f'💡 {p["reference"]}</div>',
                    unsafe_allow_html=True,
                )
            if st.button(f"查看 {p['company_name']} →", key=f"prio_{p['id']}", use_container_width=True):
                st.session_state['current_page'] = "客户工作台"
                st.session_state['ws_selected_id'] = p['id']
                st.rerun()

    st.markdown('<div style="height:0.6rem;"></div>', unsafe_allow_html=True)

    # =========================================================
    # 2. 开发阶段分布 (紧凑展示)
    # =========================================================
    if not df.empty and 'focused' in df.columns:
        focused_df = df[(df['focused'] == 1) & (df['archived'] == 0)]
    else:
        focused_df = df

    if not focused_df.empty:
        stage_keys = ["初次开发", "已发开发信", "已报价", "样品阶段", "已成交"]
        stage_labels = ["🆕 初次开发", "📧 已发开发信", "💬 已报价", "📦 样品", "✅ 成交"]
        stage_colors = ["#3b5fd9", "#b45309", "#15803d", "#7c3aed", "#16a34a"]
        counts = []
        for sk in stage_keys:
            if sk == "已发开发信":
                cnt = focused_df[focused_df['development_status'].str.contains('已发', na=False) &
                          focused_df['development_status'].str.contains('开发信', na=False)].shape[0]
            else:
                cnt = focused_df[focused_df['development_status'] == sk].shape[0]
            counts.append(cnt)

        parts = ''
        for i, sk in enumerate(stage_keys):
            color = stage_colors[i] if counts[i] > 0 else '#94a3b8'
            bold = 'font-weight:600;' if counts[i] > 0 else ''
            parts += f'<span style="color:{color};{bold}">{stage_labels[i]} {counts[i]}</span>'
            if i < len(stage_keys) - 1:
                parts += ' <span style="color:#d1d5db;">·</span> '
        st.markdown(
            f'<div style="font-size:0.82rem;padding:6px 0 2px 0;">{parts}</div>',
            unsafe_allow_html=True,
        )

        # 一键跳转作战名单
        if st.button("👥 去客户工作台查看全部 →", key="goto_workspace", use_container_width=True):
            st.session_state['current_page'] = "客户工作台"
            st.rerun()

    if df.empty:
        st.info("暂无客户数据，去「客户工作台」添加第一个客户吧！")
        if st.button("👥 去客户工作台"):
            st.session_state['current_page'] = "客户工作台"
            st.rerun()
        return

    st.markdown('<div style="height:0.8rem;"></div>', unsafe_allow_html=True)

    # =========================================================
    # 3. 分析每个作战客户 → 紧急 / 次优先
    # =========================================================
    urgent_list = []
    secondary_list = []

    for _, row in focused_df.iterrows():
        # 已标记为不合适的客户不参与跟进提醒
        if str(row.get('development_status', '')).strip() == '不合适':
            continue
        cid = row['id']
        name = row['company_name']
        country = str(row.get('country', '') or '')
        grade = str(row.get('customer_grade', 'C'))
        grade_label = f"{grade}级" if grade in ('A', 'B', 'C') else grade
        health = db.get_customer_health(row.get('last_follow_up_date'))

        fud = row.get('follow_up_date')
        manual_due = None
        if fud and pd.notna(fud):
            try:
                manual_due = pd.to_datetime(fud).date()
            except Exception:
                pass

        next_date, next_msg = db.calculate_next_follow_up(cid)

        is_urgent = False
        reason = ""
        overdue_days = 0

        if manual_due and manual_due <= today:
            is_urgent = True
            overdue_days = (today - manual_due).days
            if overdue_days == 0:
                reason = "今日跟进"
            else:
                reason = f"逾期{overdue_days}天"

        if next_date and next_date <= today and not is_urgent:
            is_urgent = True
            overdue_days = (today - next_date).days
            reason = next_msg

        is_secondary = False
        if not is_urgent:
            if manual_due and manual_due > today:
                pass
            elif next_date and 0 < (next_date - today).days <= 3:
                is_secondary = True
                reason = f"{next_msg}（{(next_date - today).days}天后）"
            elif health['status'] == 'cooling':
                is_secondary = True
                reason = "变凉中"

        follow_up_str = ''
        if manual_due:
            follow_up_str = manual_due.isoformat()
        elif next_date:
            follow_up_str = next_date.isoformat()

        entry = {
            'id': cid, 'name': name, 'country': country, 'grade': grade_label,
            'grade_raw': grade, 'follow_up_date': follow_up_str,
            'overdue_days': overdue_days, 'reason': reason,
        }

        if is_urgent:
            urgent_list.append(entry)
        elif is_secondary:
            secondary_list.append(entry)

    # 排序：逾期越久越前，同逾期 A 优先
    urgent_list.sort(key=lambda e: (
        -e['overdue_days'],
        0 if e['grade_raw'] == 'A' else 1 if e['grade_raw'] == 'B' else 2
    ))
    secondary_list.sort(key=lambda e: (
        0 if e['grade_raw'] == 'A' else 1 if e['grade_raw'] == 'B' else 2
    ))

    # =========================================================
    # 4. 🔥 今天必须处理
    # =========================================================
    if urgent_list:
        st.markdown(
            f'<div class="section-header">'
            f'<span style="font-size:1.2rem;">🔥</span>'
            f'<span class="title">今天必须处理</span>'
            f'<span class="badge" style="background:#fef2f2;color:#dc2626;">{len(urgent_list)}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

        for c in urgent_list:
            is_overdue = "逾期" in c['reason']
            bg = "#fef2f2" if is_overdue else "#fffbeb"
            border = "#ef4444" if is_overdue else "#f59e0b"
            overdue_color = "#dc2626" if is_overdue else "#d97706"

            follow_display = c['follow_up_date'] if c['follow_up_date'] else '—'
            flag = flag_emoji(c['country'])

            st.markdown(
                f'<div class="urgent-row" style="background:{bg};border-left-color:{border};">'
                f'<div class="left">'
                f'<span class="name">{html.escape(c["name"][:45])}</span>'
                f'<span style="font-size:0.85rem;">{flag} {html.escape(c["country"][:15])}</span>'
                f'<span class="tag grade-{c["grade_raw"].lower()}">{html.escape(c["grade"])}</span>'
                f'</div>'
                f'<div class="right">'
                f'<span class="date">跟进 {follow_display}</span>'
                f'<span class="overdue" style="color:{overdue_color};">{html.escape(c["reason"])}</span>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            col1, col2 = st.columns([1, 1])
            with col1:
                if st.button("去处理 →", key=f"go_{c['id']}", use_container_width=True):
                    st.session_state['current_page'] = "客户工作台"
                    st.session_state['ws_selected_id'] = c['id']
                    st.rerun()
            with col2:
                with st.popover("✓ 已跟进", use_container_width=True):
                    with st.form(key=f"pop_follow_{c['id']}", clear_on_submit=True):
                        ev_type = st.selectbox("跟进方式",
                                               ["跟进邮件", "电话沟通", "WhatsApp", "客户回复", "样品沟通", "其他"])
                        note = st.text_input("备注", placeholder="已发跟进邮件 / 电话未接通…")
                        sub1, sub2 = st.columns(2)
                        with sub1:
                            submitted = st.form_submit_button("✓ 确认", type="primary", use_container_width=True)
                        with sub2:
                            cancelled = st.form_submit_button("取消", use_container_width=True)
                        if submitted:
                            ok, err = db.mark_followup_done(c['id'], ev_type, note)
                            if ok:
                                st.success("已记录！")
                                st.rerun()
                            else:
                                st.error(f"操作失败：{err}")
                        if cancelled:
                            st.rerun()
    else:
        st.success("🎉 今天没有待处理的客户，干得漂亮！")

    # =========================================================
    # 5. ⚡ 次优先
    # =========================================================
    if secondary_list:
        st.markdown('<div style="height:0.4rem;"></div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="section-header">'
            f'<span style="font-size:1.2rem;">⚡</span>'
            f'<span class="title">次优先</span>'
            f'<span class="badge" style="background:#f8fafc;color:#64748b;">{len(secondary_list)}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

        for c in secondary_list:
            follow_display = c['follow_up_date'] if c['follow_up_date'] else '—'
            flag = flag_emoji(c['country'])

            st.markdown(
                f'<div class="secondary-row">'
                f'<div class="left">'
                f'<span class="name">{html.escape(c["name"][:45])}</span>'
                f'<span class="meta">{flag} {html.escape(c["country"][:12])}</span>'
                f'<span class="tag grade-{c["grade_raw"].lower()}" style="font-size:0.65rem;">{html.escape(c["grade"])}</span>'
                f'<span class="meta">跟进 {follow_display}</span>'
                f'</div>'
                f'<div class="right">{html.escape(c["reason"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            if st.button("去看看", key=f"sec_{c['id']}", use_container_width=False):
                st.session_state['current_page'] = "客户工作台"
                st.session_state['ws_selected_id'] = c['id']
                st.rerun()

    st.markdown("---")
    st.markdown(
        '<span style="color:#94a3b8;font-size:0.78rem;">'
        '去「客户工作台」查看全部客户 · 去「设置」管理团队和备份数据</span>',
        unsafe_allow_html=True,
    )

