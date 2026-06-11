import streamlit as st
import sys
import os

st.set_page_config(
    page_title="PPE客户开发工作区",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        'Get Help': None,
        'Report a bug': None,
        'About': "PPE SDR Assistant v5.1"
    }
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
css_path = os.path.join(BASE_DIR, "assets", "styles.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

sys.path.append(BASE_DIR)

from pages.home import render_home_page
from pages.workspace import render_workspace
from pages.settings import render_settings

st.markdown("""
<style>
    [data-testid="stSidebarNav"] { display: none; }
</style>
""", unsafe_allow_html=True)

if 'current_page' not in st.session_state:
    st.session_state['current_page'] = "首页"

with st.sidebar:
    st.markdown("""
    <div style="display:flex;align-items:center;gap:10px;padding:8px 0 16px 0;">
        <span style="font-size:28px;">📊</span>
        <span style="font-size:18px;font-weight:700;color:#0f172a;">PPE SDR</span>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("---")

    current_page = st.session_state.get('current_page', '首页')
    current_view = st.session_state.get('ws_view', 'focused')

    def nav_btn(label, page, view=None, key=None):
        is_active = (page == current_page) and (view is None or view == current_view)
        bg = "#3b82f6;color:white;font-weight:600" if is_active else "transparent;color:#475569"
        if st.button(label, key=key or f"nav_{view or page}", use_container_width=True):
            st.session_state['current_page'] = page
            if view:
                st.session_state['ws_view'] = view
            for k in ['ws_selected_id', 'ws_show_import', 'ws_new_customer', 'ws_edit_id']:
                st.session_state.pop(k, None)
            st.session_state['ws_page'] = 0
            st.rerun()

    # ── 首页 ──
    nav_btn("🏠  首页", "首页")

    st.markdown('<div style="font-size:0.72rem;color:#94a3b8;padding:6px 4px 2px 4px;letter-spacing:1px;">客户池</div>', unsafe_allow_html=True)
    nav_btn("   🟢 作战名单", "客户工作台", "focused", "nav_focused")
    nav_btn("   📋 全部客户", "客户工作台", "all", "nav_all")

    st.markdown('<div style="font-size:0.72rem;color:#94a3b8;padding:6px 4px 2px 4px;letter-spacing:1px;">销售推进</div>', unsafe_allow_html=True)
    nav_btn("   💬 已回复", "客户工作台", "replied", "nav_replied")
    nav_btn("   💰 已报价", "客户工作台", "quoted", "nav_quoted")
    nav_btn("   📦 已寄样", "客户工作台", "sampled", "nav_sampled")
    nav_btn("   ✅ 已成交", "客户工作台", "closed", "nav_closed")

    st.markdown('<div style="font-size:0.72rem;color:#94a3b8;padding:6px 4px 2px 4px;letter-spacing:1px;">开发记录</div>', unsafe_allow_html=True)
    nav_btn("   🔒 撞单记录", "客户工作台", "collision", "nav_collision")

    st.markdown("---")

    # 已归档入口（低调）
    st.markdown(
        f'<div style="text-align:right;font-size:0.78rem;margin-bottom:6px;">'
        f'<a href="#" onclick="return false;" style="color:#94a3b8;text-decoration:none;">📦 已归档</a></div>',
        unsafe_allow_html=True)
    if st.button("📦 已归档", key="nav_archived", use_container_width=True,
                  help="查看已归档客户"):
        st.session_state['current_page'] = "客户工作台"
        st.session_state['ws_view'] = 'archived'
        st.rerun()

    nav_btn("⚙️  设置", "设置")

    st.markdown("---")
    st.caption("PPE SDR Assistant v5.2")

page = st.session_state['current_page']

if page == "首页":
    render_home_page()
elif page == "客户工作台":
    render_workspace()
elif page == "设置":
    render_settings()
