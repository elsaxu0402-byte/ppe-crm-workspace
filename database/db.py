import sqlite3
import re
import os
import pandas as pd
from datetime import datetime, timedelta, date
from database import utils
from database.data import PRODUCT_RULES, TIMEZONE_MAP, CULTURE_GUIDE, CN_COUNTRY_MAP
from database.holiday_data import HOLIDAY_CALENDAR, COUNTRY_FLAGS, LUNCH_BREAK_COUNTRIES
from database.calendar_service import CalendarService
from database.timeline_service import TimelineService

class Database:
    _PRODUCT_RULES = PRODUCT_RULES
    _TIMEZONE_MAP = TIMEZONE_MAP
    _CULTURE_GUIDE = CULTURE_GUIDE
    _CN_COUNTRY_MAP = CN_COUNTRY_MAP

    def __init__(self):
        self.db_path = "ppe_customers.db"
        self._ready = False
        self._init_error = None
        self._calendar_service = CalendarService(
            self._TIMEZONE_MAP, self._CN_COUNTRY_MAP, self._CULTURE_GUIDE
        )
        self._timeline_service = TimelineService(self)
        self._ensure_ready()

    def _ensure_ready(self):
        if self._ready:
            return
        if self._init_error:
            raise Exception(self._init_error)
        try:
            self.init_database()
            self._ready = True
        except Exception as e:
            self._init_error = str(e)
            raise

    def get_connection(self):
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            return conn
        except Exception as e:
            raise Exception(f"数据库连接失败：{str(e)}")

    def init_database(self):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_name TEXT NOT NULL,
                    contact_person TEXT,
                    email TEXT,
                    phone TEXT,
                    country TEXT,
                    linkedin TEXT,
                    website TEXT,
                    customer_grade TEXT DEFAULT 'B',
                    status TEXT DEFAULT '备选',
                    industry TEXT,
                    products TEXT,
                    follow_up_date DATE,
                    notes TEXT,
                    sample_status TEXT DEFAULT '未寄出',
                    sample_send_date DATE,
                    sample_tracking_number TEXT,
                    sample_feedback TEXT,
                    whatsapp TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    assigned_to TEXT DEFAULT 'Elsa',
                    owner_department TEXT DEFAULT '外贸部',
                    development_status TEXT DEFAULT '初次开发',
                    source TEXT DEFAULT 'Google',
                    last_follow_up_date DATE,
                    batch_month TEXT,
                    auto_score INTEGER DEFAULT 0,
                    reply_status TEXT DEFAULT '',
                    focused INTEGER DEFAULT 0,
                    archived INTEGER DEFAULT 0,
                    collision_status TEXT DEFAULT '无'
                )
            """)

            cursor.execute("PRAGMA table_info(customers)")
            existing_columns = [row[1] for row in cursor.fetchall()]
            new_columns = [
                ('assigned_to', 'TEXT', 'Elsa'),
                ('owner_department', 'TEXT', '外贸部'),
                ('development_status', 'TEXT', '初次开发'),
                ('source', 'TEXT', 'Google'),
                ('last_follow_up_date', 'DATE', None),
                ('batch_month', 'TEXT', None),
                ('auto_score', 'INTEGER', 0),
                ('reply_status', 'TEXT', ''),
                ('focused', 'INTEGER', 0),
                ('archived', 'INTEGER', 0),
                ('collision_status', 'TEXT', '无'),
            ]
            for col, typ, default in new_columns:
                if col not in existing_columns:
                    if default is not None:
                        cursor.execute(f"ALTER TABLE customers ADD COLUMN {col} {typ} DEFAULT '{default}'")
                    else:
                        cursor.execute(f"ALTER TABLE customers ADD COLUMN {col} {typ}")

            # 迁移：已有客户自动归入当前月份
            cur_month = datetime.now().strftime('%Y-%m')
            cursor.execute("UPDATE customers SET batch_month = ? WHERE batch_month IS NULL", (cur_month,))

            # 迁移：已有客户 backfill collision_status（之前版本未设置此字段）
            cursor.execute("""
                UPDATE customers SET collision_status = '疑似重复'
                WHERE (collision_status IS NULL OR collision_status = '无')
                AND id IN (SELECT DISTINCT customer_id FROM follow_up_timeline WHERE event_type = '冲突提醒')
            """)
            cursor.execute("""
                UPDATE customers SET collision_status = '撞客户警告'
                WHERE (collision_status IS NULL OR collision_status = '无')
                AND id IN (SELECT DISTINCT customer_id FROM follow_up_timeline WHERE event_type = '撞客户警告')
            """)

            # 迁移：co_worker_customers 添加 last_result 列
            try:
                cursor.execute("ALTER TABLE co_worker_customers ADD COLUMN last_result TEXT")
            except Exception:
                pass

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS email_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    email_subject TEXT,
                    email_content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (customer_id) REFERENCES customers (id) ON DELETE CASCADE
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_base (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setting_key TEXT UNIQUE NOT NULL,
                    setting_value TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS email_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT,
                    subject TEXT,
                    content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS follow_up_timeline (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    event_content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (customer_id) REFERENCES customers (id) ON DELETE CASCADE
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS co_worker_customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    co_worker_name TEXT NOT NULL,
                    company_name TEXT,
                    contact_person TEXT,
                    email TEXT,
                    notes TEXT,
                    last_result TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS team_members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # 默认团队成员
            default_members = ['Elsa', '张三', '李四']
            for name in default_members:
                cursor.execute("""
                    INSERT OR IGNORE INTO team_members (name) VALUES (?)
                """, (name,))

            default_settings = {
                'company_intro': """KEYSTONE is the international brand of Jiangsu Kexu Textile Technology Co., Ltd. (est. 2000, Changzhou, China).
We are Asia's first HPPE staple fiber yarn producer—one of only three globally. Our core is engineered cut-resistant and abrasion-resistant yarns and fabrics for industrial PPE, with FR as a complementary compound function when needed. In-house from fiber through fabric, zero outsourcing. 25 years, 84 patents. We serve 80%+ of China's protective equipment manufacturers and count Dupont and Panasonic as strategic partners.""",
                'ai_email_prompt': """常州科旭纺织开发信核心规则（SOP V5 防切割导向）：
1. 第一封唯一目标：不被删 + 专业感 + 同行感
2. 正文≤5行，短、克制、纯文本
3. 只讲1个观察点或1个痛点
4. 低压力收尾，给客户退路
5. 首封必定以防切割/耐磨切入，阻燃仅在有复合需求时提及
6. 成品（手套/袖套）首封不提，客户问了再说
7. 禁用套话：We are a professional manufacturer...
8. 禁用：Best price、Leading supplier、improve、solve、guarantee
9. 第一封无附件、无链接、无PDF
10. 标题像同事往来，含客户业务关键词
11. 发送纪律：当地工作日09:30-10:30，周二至周四优先，每天≤20封
12. 追求"同行交流感"，允许不完整句子、口语化、短句、留白
13. 每封核心技术词≤2个，避免术语堆叠和brochure风格
14. 用may help/might be relevant/we've seen/could be useful替代绝对化表达
15. 优先同行语气：Curious how.../We've seen.../Noticed.../Quick question...
16. 减少We provide.../We support.../We offer.../We manufacture...
17. 每次生成随机变化：开场长度、收尾方式至少变2项
18. 用"engineered cut-resistant yarns & fabrics"替代"we sell fabric\"""",
                'customer_grade_rules': """A级客户标准：
- 有明确的PPE/防护产品线
- 有欧洲/北美市场
- 有相关认证
- 有工业客户群体
- 有研发/技术团队

B级客户标准：
- 有相关产品，但技术属性较弱
- 贸易商/分销商
- 市场范围较小

C级客户标准：
- 产品不匹配
- 只关注价格
- 无明确防护需求""",
                'sop_rules': """开发SOP（防切割/耐磨导向）：
1. 先背调客户网站/LinkedIn，确认EN388等级和产品线，提取1个钩子
2. 判断客户类型：纱线采购商（手套/护具织造厂）> 面料采购商（服装厂）> 贸易商 > 复合需求客户
3. 按客户岗位选优势：技术岗讲手感/断头率/洗涤衰减，采购岗讲成本15-20%/MOQ 100kg/交期，贸易商讲全等级/小批量/98% GRS
4. 发送个性化开发邮件（≤5行，含1个信任钩子，追求同行交流感）
5. 7个工作日后跟进一次
6. 成品（手套/袖套/服装）首封不提，阻燃不单独切入
7. 纯阻燃/纯电弧/纯焊接/纯消防客户 → PASS""",
                'protection_days': '30',
                'release_days': '90'
            }

            for key, value in default_settings.items():
                cursor.execute("""
                    INSERT OR IGNORE INTO system_settings (setting_key, setting_value)
                    VALUES (?, ?)
                """, (key, value))

            conn.commit()
            conn.close()
        except Exception as e:
            self._init_error = f"数据库初始化失败：{str(e)}"

    def check_customer_conflict(self, customer_data, exclude_id=None):
        conflicts = []
        conn = self.get_connection()
        query = "SELECT * FROM customers WHERE 1=1"
        params = []
        if exclude_id:
            query += " AND id != ?"
            params.append(exclude_id)

        df = pd.read_sql(query, conn, params=params)
        conn.close()

        if df.empty:
            return 0, []

        new_company = str(customer_data.get('company_name', '')).strip().lower()
        new_email = str(customer_data.get('email', '')).strip().lower()
        new_website = str(customer_data.get('website', '')).strip().lower()
        new_phone = str(customer_data.get('phone', '')).strip()
        new_whatsapp = str(customer_data.get('whatsapp', '')).strip()
        new_linkedin = str(customer_data.get('linkedin', '')).strip().lower()
        new_domain = utils.extract_domain(new_email) or utils.extract_domain(new_website)

        for _, existing in df.iterrows():
            existing = dict(existing)
            existing_id = existing['id']
            existing_company = str(existing['company_name']).strip().lower()
            existing_email = str(existing['email']).strip().lower()
            existing_website = str(existing['website']).strip().lower()
            existing_phone = str(existing['phone']).strip()
            existing_whatsapp = str(existing['whatsapp']).strip()
            existing_linkedin = str(existing['linkedin']).strip().lower()
            existing_assigned = existing['assigned_to']
            existing_status = existing['development_status']
            existing_last_follow = existing['last_follow_up_date']

            if new_company and new_company == existing_company:
                return 3, [{
                    'level': 'danger',
                    'message': f"🔴 完全重复！该客户已由 {existing_assigned} 开发",
                    'details': f"客户ID：{existing_id} | 状态：{existing_status} | 最后跟进：{existing_last_follow or '未跟进'}",
                    'customer_id': existing_id
                }]
            if new_email and new_email == existing_email:
                return 3, [{
                    'level': 'danger',
                    'message': f"🔴 完全重复！该邮箱已存在于客户 {existing['company_name']}",
                    'details': f"负责人：{existing_assigned} | 状态：{existing_status}",
                    'customer_id': existing_id
                }]

            if new_domain and new_domain == (utils.extract_domain(existing_email) or utils.extract_domain(existing_website)):
                conflicts.append({
                    'level': 'warning',
                    'message': f"🟠 高度疑似！域名 {new_domain} 已存在于客户 {existing['company_name']}",
                    'details': f"可能是同一家集团/子公司，建议确认后再继续 | 负责人：{existing_assigned}",
                    'customer_id': existing_id
                })
            if new_website and new_website == existing_website:
                conflicts.append({
                    'level': 'warning',
                    'message': f"🟠 高度疑似！网站相同：{new_website}",
                    'details': f"已存在客户：{existing['company_name']} | 负责人：{existing_assigned}",
                    'customer_id': existing_id
                })
            if new_phone and new_phone == existing_phone:
                conflicts.append({
                    'level': 'info',
                    'message': f"🟡 联系人重复！电话已存在于客户 {existing['company_name']}",
                    'details': f"可能是集团采购或转岗 | 负责人：{existing_assigned}",
                    'customer_id': existing_id
                })
            if new_whatsapp and new_whatsapp == existing_whatsapp:
                conflicts.append({
                    'level': 'info',
                    'message': f"🟡 联系人重复！WhatsApp已存在于客户 {existing['company_name']}",
                    'details': f"可能是集团采购或转岗 | 负责人：{existing_assigned}",
                    'customer_id': existing_id
                })
            if new_linkedin and new_linkedin == existing_linkedin:
                conflicts.append({
                    'level': 'info',
                    'message': f"🟡 联系人重复！LinkedIn已存在于客户 {existing['company_name']}",
                    'details': f"可能是集团采购或转岗 | 负责人：{existing_assigned}",
                    'customer_id': existing_id
                })

        if conflicts:
            return 2, conflicts
        return 0, []

    def check_customer_protection(self, customer_id, current_user='Elsa'):
        customer, err = self.get_customer(customer_id)
        if err or not customer:
            return True, "客户不存在"
        protection_days = int(self.get_setting('protection_days') or 30)
        release_days = int(self.get_setting('release_days') or 90)
        assigned_to = customer['assigned_to']
        last_follow_up = customer['last_follow_up_date']

        if assigned_to == current_user:
            return True, "自己的客户"
        if not assigned_to:
            return True, "客户未分配"
        if last_follow_up:
            try:
                last_date = datetime.strptime(last_follow_up, '%Y-%m-%d').date()
                if (datetime.now().date() - last_date).days > release_days:
                    return True, f"客户已自动释放（{release_days}天无跟进）"
            except Exception:
                pass
        return False, f"客户处于 {assigned_to} 的{protection_days}天保护期内，禁止修改"

    def add_customer(self, customer_data):
        try:
            conflict_level, conflicts = self.check_customer_conflict(customer_data)
            if conflict_level == 3:
                return None, conflicts[0]['message']

            fixed_fields = [
                'company_name', 'contact_person', 'email', 'phone', 'whatsapp',
                'country', 'website', 'linkedin', 'industry', 'products',
                'source', 'development_status', 'notes',
                'customer_grade', 'last_follow_up_date', 'assigned_to', 'status',
                'batch_month', 'focused'
            ]

            if 'last_follow_up_date' not in customer_data or not customer_data.get('last_follow_up_date'):
                customer_data['last_follow_up_date'] = datetime.now().strftime('%Y-%m-%d')
            customer_data.setdefault('assigned_to', 'Elsa')
            customer_data.setdefault('status', '正在跟进')
            customer_data.setdefault('batch_month', datetime.now().strftime('%Y-%m'))
            customer_data.setdefault('focused', 0)

            clean_data = {k: customer_data.get(k, '') for k in fixed_fields}

            conn = self.get_connection()
            cursor = conn.cursor()
            fields = list(clean_data.keys())
            placeholders = ', '.join(['?' for _ in fields])
            values = [clean_data[f] for f in fields]

            query = f"INSERT INTO customers ({', '.join(fields)}) VALUES ({placeholders})"
            cursor.execute(query, values)
            customer_id = cursor.lastrowid

            # ===== 修 bug：如果导入的开发进度已表明发过信，自动补 timeline =====
            dev_status = str(clean_data.get('development_status', '')).strip()
            is_sent = (
                dev_status in ('已报价', '样品阶段', '已成交')
                or '已发' in dev_status
                or '已加whatsapp' in dev_status
            )
            if is_sent:
                cursor.execute("""
                    INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                    VALUES (?, ?, ?)
                """, (customer_id, "生成邮件",
                      f"导入标记：客户在表格中已标注为「{dev_status}」，跳过首轮开发"))
                cursor.execute("""
                    UPDATE customers SET last_follow_up_date = ? WHERE id = ?
                """, (datetime.now().strftime('%Y-%m-%d'), customer_id))

            cursor.execute("""
                INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                VALUES (?, ?, ?)
            """, (customer_id, "创建客户", f"成功新建客户档案 | 等级：{clean_data['customer_grade']}级"))

            if conflicts:
                conflict_msg = "; ".join([c['message'] for c in conflicts])
                cursor.execute("""
                    INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                    VALUES (?, ?, ?)
                """, (customer_id, "冲突提醒", conflict_msg))
                cursor.execute("""
                    UPDATE customers SET collision_status = ? WHERE id = ?
                """, ('疑似重复', customer_id))

            # 保护检查
            try:
                p_warns = self.check_protection_conflict(
                    clean_data.get('company_name', ''),
                    clean_data.get('contact_person', ''),
                    clean_data.get('email', '')
                )
                if p_warns:
                    for pw in p_warns:
                        cursor.execute("""
                            INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                            VALUES (?, ?, ?)
                        """, (customer_id, "撞客户警告", pw['message']))
                    cursor.execute("""
                        UPDATE customers SET collision_status = ? WHERE id = ?
                    """, ('撞客户警告', customer_id))
            except Exception:
                pass

            conn.commit()
            conn.close()
            return customer_id, conflicts
        except Exception as e:
            return None, str(e)

    def batch_import_customers(self, df, batch_month=None):
        """批量导入客户，自动识别表格字段映射。返回 (成功数, 重复数, 更新数, 失败数, 错误信息)"""
        col_map = {
            '公司': 'company_name', '公司名称': 'company_name',
            '国家': 'country',
            '公司定位': 'industry',
            '业务对接': 'products',
            '联系方式': '_contacts_raw',
            '开发进度': 'development_status',
            '客户意向': 'customer_grade',
            '客户等级': 'customer_grade',
            '备注': 'notes',
        }

        direct_fields = ['company_name', 'contact_person', 'email', 'phone', 'country',
                         'linkedin', 'website', 'products', 'notes', 'customer_grade',
                         'status', 'whatsapp', 'industry', 'development_status', 'source']

        success_count = 0
        duplicate_count = 0
        updated_count = 0
        error_count = 0
        first_error = None
        imported_ids = []

        def clean_text(val):
            if not val:
                return ''
            s = str(val)
            s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', s)
            s = s.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
            return re.sub(r'\s+', ' ', s).strip()

        for _, row in df.iterrows():
            data = {}
            has_mapped = False

            for excel_col, crm_field in col_map.items():
                if excel_col in df.columns and pd.notna(row[excel_col]):
                    raw_val = clean_text(row[excel_col])
                    if crm_field == '_contacts_raw':
                        email, phone, person = utils.parse_contacts(raw_val)
                        data['email'] = email
                        data['phone'] = phone
                        if person:
                            data['contact_person'] = person
                        has_mapped = True
                    elif crm_field == 'notes':
                        if not raw_val.startswith('=DISPIMG'):
                            data[crm_field] = raw_val
                        has_mapped = True
                    else:
                        data[crm_field] = raw_val
                        has_mapped = True

            if not has_mapped:
                for field in direct_fields:
                    if field in df.columns and pd.notna(row[field]):
                        data[field] = str(row[field]).strip()

            company = data.get('company_name', '')
            if not company or any(kw in company for kw in ['日开发完', '开发完第', '------', '=====', '小计']):
                continue

            data.setdefault('development_status', '初次开发')
            data.setdefault('status', '正在跟进')
            if batch_month:
                data['batch_month'] = batch_month

            cid, result = self.add_customer(data)
            if cid:
                success_count += 1
                imported_ids.append(cid)
            elif result and isinstance(result, str) and '重复' in result:
                # 重复客户 → 用导入的数据更新已有客户（覆盖非空字段）
                try:
                    _, dup_conflicts = self.check_customer_conflict(data)
                    if dup_conflicts and dup_conflicts[0].get('customer_id'):
                        eid = dup_conflicts[0]['customer_id']
                        conn = self.get_connection()
                        cursor = conn.cursor()

                        update_fields = []
                        update_values = []
                        for f in ['development_status', 'customer_grade', 'contact_person',
                                   'phone', 'whatsapp', 'email', 'website', 'linkedin',
                                   'products', 'industry', 'country', 'source', 'notes']:
                            v = data.get(f, '')
                            if v:
                                update_fields.append(f)
                                update_values.append(v)

                        if update_fields:
                            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                            update_fields.append('updated_at')
                            update_values.append(now)
                            set_clause = ', '.join([f"{f} = ?" for f in update_fields])
                            update_values.append(eid)
                            cursor.execute(
                                f"UPDATE customers SET {set_clause} WHERE id = ?",
                                update_values
                            )

                        # 记录更新到时间轴
                        changed = [f for f in ['development_status', 'customer_grade', 'contact_person',
                                                'phone', 'whatsapp', 'products', 'industry', 'country', 'notes']
                                   if data.get(f, '')]
                        if changed:
                            cursor.execute("""
                                INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                                VALUES (?, ?, ?)
                            """, (eid, "客户更新",
                                  f"导入更新：{', '.join(changed)} 已同步"))

                        conn.commit()
                        conn.close()
                        updated_count += 1
                        continue
                except Exception:
                    pass
                duplicate_count += 1
            else:
                error_count += 1
                if first_error is None and isinstance(result, str):
                    first_error = result
        return success_count, duplicate_count, updated_count, error_count, first_error, imported_ids

    ALLOWED_CUSTOMER_FIELDS = frozenset({
        'company_name', 'contact_person', 'email', 'phone', 'whatsapp',
        'country', 'website', 'linkedin', 'industry', 'products',
        'source', 'development_status', 'notes',
        'customer_grade', 'last_follow_up_date', 'assigned_to', 'status',
        'batch_month', 'follow_up_date', 'updated_at', 'owner_department',
        'sample_status', 'sample_send_date', 'sample_tracking_number', 'sample_feedback',
        'focused', 'archived', 'collision_status',
    })

    def update_customer(self, customer_id, customer_data, current_user='Elsa'):
        try:
            can_edit, msg = self.check_customer_protection(customer_id, current_user)
            if not can_edit:
                return False, msg
            conflict_level, conflicts = self.check_customer_conflict(customer_data, exclude_id=customer_id)
            if conflict_level == 3:
                return False, conflicts[0]['message']

            customer_data['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            # 只保留白名单内的字段，防止 SQL 注入
            safe_data = {k: v for k, v in customer_data.items() if k in self.ALLOWED_CUSTOMER_FIELDS}
            conn = self.get_connection()
            cursor = conn.cursor()
            set_clause = ', '.join([f"{k} = ?" for k in safe_data.keys()])
            values = list(safe_data.values()) + [customer_id]
            query = f"UPDATE customers SET {set_clause} WHERE id = ?"
            cursor.execute(query, values)
            cursor.execute("""
                INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                VALUES (?, ?, ?)
            """, (customer_id, "更新信息", "客户资料已修改更新"))
            conn.commit()
            conn.close()
            return True, conflicts
        except Exception as e:
            return False, str(e)

    def delete_customer(self, customer_id, current_user='Elsa'):
        try:
            can_edit, msg = self.check_customer_protection(customer_id, current_user)
            if not can_edit:
                return False, msg
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
            cursor.execute("DELETE FROM email_history WHERE customer_id = ?", (customer_id,))
            cursor.execute("DELETE FROM follow_up_timeline WHERE customer_id = ?", (customer_id,))
            conn.commit()
            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    def get_customer(self, customer_id):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
            customer = cursor.fetchone()
            conn.close()
            return dict(customer) if customer else None, None
        except Exception as e:
            return None, str(e)

    def get_all_customers(self):
        try:
            conn = self.get_connection()
            df = pd.read_sql("SELECT * FROM customers ORDER BY created_at DESC", conn)
            conn.close()
            return df, None
        except Exception as e:
            return pd.DataFrame(), str(e)

    def add_timeline_event(self, customer_id, event_type, event_content):
        return self._timeline_service.add_event(customer_id, event_type, event_content)

    def get_customer_follow_up_stats(self, customer_id):
        return self._timeline_service.get_follow_up_stats(customer_id)

    def get_all_customers_with_stats(self):
        """获取所有客户并附带跟进次数和最后活动时间"""
        try:
            conn = self.get_connection()
            df = pd.read_sql("SELECT * FROM customers ORDER BY created_at DESC", conn)
            if df.empty:
                conn.close()
                return df, None
            stats_df = pd.read_sql("""
                SELECT customer_id, COUNT(*) as event_count,
                       MAX(created_at) as last_event_time
                FROM follow_up_timeline GROUP BY customer_id
            """, conn)
            conn.close()
            df = df.merge(stats_df, left_on='id', right_on='customer_id', how='left')
            df['event_count'] = df['event_count'].fillna(0).astype(int)
            return df, None
        except Exception as e:
            return pd.DataFrame(), str(e)

    def get_monthly_funnel_stats(self):
        """首页漏斗统计：本月新增、作战名单、回复/报价/样品/成交"""
        try:
            conn = self.get_connection()
            total = pd.read_sql("SELECT COUNT(*) as c FROM customers", conn).iloc[0]['c']
            cur_month = datetime.now().strftime('%Y-%m')
            monthly_new = pd.read_sql(
                "SELECT COUNT(*) as c FROM customers WHERE batch_month=?", conn, params=[cur_month]
            ).iloc[0]['c']
            focused = pd.read_sql(
                "SELECT COUNT(*) as c FROM customers WHERE focused=1 AND archived=0", conn
            ).iloc[0]['c']
            replied = pd.read_sql(
                "SELECT COUNT(*) as c FROM customers WHERE reply_status='已回复'", conn
            ).iloc[0]['c']
            quoted = pd.read_sql(
                "SELECT COUNT(*) as c FROM customers WHERE reply_status='已报价'", conn
            ).iloc[0]['c']
            sampled = pd.read_sql(
                "SELECT COUNT(*) as c FROM customers WHERE reply_status='已寄样'", conn
            ).iloc[0]['c']
            closed = pd.read_sql(
                "SELECT COUNT(*) as c FROM customers WHERE reply_status='已成交'", conn
            ).iloc[0]['c']
            conn.close()
            active = focused or 1
            return {
                'monthly_new': monthly_new,
                'focused_count': focused,
                'total_all': total,
                'replied': replied,
                'reply_rate': round(replied / active * 100, 1),
                'quoted': quoted,
                'quote_rate': round(quoted / active * 100, 1),
                'sampled': sampled,
                'sample_rate': round(sampled / active * 100, 1),
                'closed': closed,
            }
        except Exception as e:
            return {'monthly_new': 0, 'focused_count': 0, 'total_all': 0,
                    'replied': 0, 'reply_rate': 0, 'quoted': 0, 'quote_rate': 0,
                    'sampled': 0, 'sample_rate': 0, 'closed': 0}

    def get_today_priority_customers(self, limit=10):
        """首页 Top N 紧急客户：逾期/今日跟进 + 当地时区状态"""
        try:
            conn = self.get_connection()
            df = pd.read_sql(
                "SELECT * FROM customers WHERE focused=1 AND archived=0"
                " AND (development_status IS NULL OR development_status != '不合适')"
                " AND (collision_status IS NULL OR collision_status = '无')"
                " ORDER BY customer_grade ASC, last_follow_up_date ASC LIMIT ?",
                conn, params=[limit * 3]
            )
            conn.close()
        except Exception:
            return []

        results = []
        today = date.today()
        for _, row in df.iterrows():
            cid = row['id']
            fud = row.get('follow_up_date')
            manual_due = None
            if fud and pd.notna(fud):
                try:
                    manual_due = pd.to_datetime(fud).date()
                except Exception:
                    pass

            next_date, next_ref = self.calculate_next_follow_up(cid)

            due_date = manual_due or next_date
            if not due_date:
                continue

            is_urgent = due_date <= today
            if not is_urgent and (due_date - today).days > 3:
                continue

            country = str(row.get('country', '') or '')
            flag = utils.flag_emoji(country)
            local_time = "--:--"
            work_status = ""
            try:
                lt, ws, _ = self._calendar_service.get_country_local_time(
                    country.lower().strip(), LUNCH_BREAK_COUNTRIES
                )
                local_time, work_status = lt, ws
            except Exception:
                pass

            state = "🔴 HOT" if is_urgent else "🟡 WARM"
            results.append({
                'id': cid, 'state': state, 'flag': flag,
                'company_name': row['company_name'],
                'reply_status': row.get('reply_status', '') or '',
                'grade': row.get('customer_grade', 'C'),
                'local_time': local_time, 'work_status': work_status,
                'reference': next_ref or '',
            })
            if len(results) >= limit:
                break
        return results

    def get_customer_health(self, last_follow_up_date):
        return utils.get_customer_health(last_follow_up_date)

    def get_global_activity_feed(self, limit=30):
        """全局活动流：所有客户的最新动态"""
        try:
            conn = self.get_connection()
            df = pd.read_sql(f"""
                SELECT t.*, c.company_name, c.country, c.customer_grade
                FROM follow_up_timeline t
                LEFT JOIN customers c ON t.customer_id = c.id
                WHERE c.id IS NOT NULL
                ORDER BY t.created_at DESC LIMIT ?
            """, conn, params=(limit,))
            conn.close()
            return df, None
        except Exception as e:
            return pd.DataFrame(), str(e)

    def get_product_match(self, industry, products, notes=""):
        """根据客户行业/产品推荐匹配产品线"""
        text = f"{industry or ''} {products or ''} {notes or ''}".lower()
        if not text.strip():
            return []
        results = []
        for name, priority, keywords in self._PRODUCT_RULES:
            if any(k in text for k in keywords):
                results.append({'product': name, 'priority': priority})
        return results

    def get_timezone_advice(self, country):
        return self._calendar_service.get_timezone_advice(country)

    def get_cultural_advice(self, country):
        return self._calendar_service.get_cultural_advice(country)

    def get_upcoming_holidays(self, customer_df=None, days=14):
        return self._calendar_service.get_upcoming_holidays(customer_df, days=days)

    def calculate_next_follow_up(self, customer_id):
        """根据SOP节奏计算下次跟进日期"""
        customer, err = self.get_customer(customer_id)
        if err or not customer:
            return None, err
        tl_df, _ = self.get_customer_timeline(customer_id)
        email_events = tl_df[tl_df['event_type'].isin(['生成邮件', '跟进邮件'])] if not tl_df.empty else pd.DataFrame()
        email_count = len(email_events)
        today = datetime.now().date()
        last_contact = today
        if not tl_df.empty:
            try:
                last_contact = pd.to_datetime(tl_df.iloc[0]['created_at']).date()
            except Exception:
                pass
        if email_count == 0:
            # 兜底：开发进度已标注发过信 → 按首次跟进节奏算
            dev_status = str(customer.get('development_status', '')).strip()
            is_sent = (
                dev_status in ('已报价', '样品阶段', '已成交')
                or '已发' in dev_status
                or '已加whatsapp' in dev_status
            )
            if is_sent:
                lfd = customer.get('last_follow_up_date')
                if lfd:
                    try:
                        last_contact = pd.to_datetime(lfd).date()
                    except Exception:
                        pass
                d = utils.add_working_days(last_contact, 7)
                return d, f"客户标注为「{dev_status}」，按首次跟进（第1轮），7个工作日后"
            # 真的没发过
            d = utils.add_working_days(today, 1)
            return d, "尚未发送开发信，建议尽快发送"
        elif email_count == 1:
            d = utils.add_working_days(last_contact, 14)
            return d, f"首次跟进（第{email_count}轮），14个工作日后"
        elif email_count == 2:
            d = utils.add_working_days(last_contact, 21)
            return d, f"二次跟进（第{email_count}轮），21个工作日后"
        elif email_count == 3:
            d = utils.add_working_days(last_contact, 30)
            return d, f"三次跟进（第{email_count}轮），30个工作日后"
        else:
            return last_contact + timedelta(days=90), "季度轻触达，90天后"

    def get_customer_timeline(self, customer_id):
        return self._timeline_service.get_timeline(customer_id)

    def add_email_history(self, customer_id, subject, content):
        return self._timeline_service.add_email_history(customer_id, subject, content)

    def record_follow_up(self, customer_id, subject, content):
        return self._timeline_service.record_follow_up(customer_id, subject, content)

    def mark_followup_done(self, customer_id, event_type="跟进邮件", event_content=""):
        """一键已跟进：记录跟进事件 + 计算SOP下次日期 + 更新跟进日期"""
        try:
            today_str = datetime.now().strftime('%Y-%m-%d')
            content = event_content.strip() or f"{event_type} — 已完成跟进"

            conn = self.get_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                VALUES (?, ?, ?)
            """, (customer_id, event_type, content))

            cursor.execute("""
                UPDATE customers SET last_follow_up_date = ? WHERE id = ?
            """, (today_str, customer_id))

            # 先提交，让后续查询能看到新插入的事件
            conn.commit()
            conn.close()

            next_date, _ = self.calculate_next_follow_up(customer_id)
            if next_date:
                conn2 = self.get_connection()
                cursor2 = conn2.cursor()
                cursor2.execute("""
                    UPDATE customers SET follow_up_date = ? WHERE id = ?
                """, (next_date.isoformat(), customer_id))
                conn2.commit()
                conn2.close()

            return True, None
        except Exception as e:
            return False, str(e)

    def get_email_history(self, customer_id):
        return self._timeline_service.get_email_history(customer_id)

    def get_setting(self, key):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT setting_value FROM system_settings WHERE setting_key = ?", (key,))
            result = cursor.fetchone()
            conn.close()
            return result['setting_value'] if result else ""
        except Exception:
            return ""

    def update_setting(self, key, value):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO system_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, ?)
            """, (key, value, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
            conn.commit()
            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    # ===== 团队成员管理 =====
    def get_team_members(self):
        try:
            conn = self.get_connection()
            df = pd.read_sql("SELECT * FROM team_members ORDER BY id", conn)
            conn.close()
            return [row['name'] for _, row in df.iterrows()], None
        except Exception as e:
            return [], str(e)

    def add_team_member(self, name):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("INSERT INTO team_members (name) VALUES (?)", (name.strip(),))
            conn.commit()
            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    def remove_team_member(self, name):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM team_members WHERE name = ?", (name,))
            conn.commit()
            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    # ===== 撞客户保护名单 =====
    def add_co_worker_customer(self, co_worker_name, company_name='', contact_person='', email='', notes='', last_result=''):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO co_worker_customers (co_worker_name, company_name, contact_person, email, notes, last_result)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (co_worker_name.strip(), company_name.strip(), contact_person.strip(), email.strip(), notes, last_result))
            conn.commit()
            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    def get_co_worker_customers(self):
        try:
            conn = self.get_connection()
            df = pd.read_sql("SELECT * FROM co_worker_customers ORDER BY co_worker_name, id", conn)
            conn.close()
            return df, None
        except Exception as e:
            return pd.DataFrame(), str(e)

    def delete_co_worker_customer(self, entry_id):
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM co_worker_customers WHERE id = ?", (entry_id,))
            conn.commit()
            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    def check_protection_conflict(self, company_name, contact_person='', email=''):
        """检查新客户是否与团队已有客户撞车，返回所有匹配的警告"""
        if not company_name and not contact_person:
            return []
        df, _ = self.get_co_worker_customers()
        if df.empty:
            return []

        warnings = []
        c_name = str(company_name or '').strip().lower()
        c_person = str(contact_person or '').strip().lower()
        c_email = str(email or '').strip().lower()

        for _, row in df.iterrows():
            level = None
            msg = ''

            r_name = str(row.get('company_name', '') or '').strip().lower()
            r_person = str(row.get('contact_person', '') or '').strip().lower()
            r_email = str(row.get('email', '') or '').strip().lower()
            coworker = row['co_worker_name']

            if c_name and r_name and c_name == r_name:
                level = 'danger'
                msg = f'🔴 [{company_name}] 公司名与 {coworker} 的客户撞车！该公司已在 {coworker} 名下'
            elif c_person and r_person and c_person == r_person:
                level = 'danger'
                msg = f'🔴 [{company_name}] 联系人「{contact_person}」与 {coworker} 的客户联系人一致！'
            elif c_email and r_email and c_email == r_email:
                level = 'danger'
                msg = f'🔴 [{company_name}] 邮箱与 {coworker} 的客户邮箱一致！'

            if level:
                warnings.append({'level': level, 'message': msg, 'co_worker': coworker})

        return warnings

    # ===== 导入时获取 sheet 列表 =====
    def get_excel_sheet_names(self, file_obj):
        """读取 Excel 文件的所有 sheet 名称"""
        try:
            xls = pd.ExcelFile(file_obj)
            return xls.sheet_names, None
        except Exception as e:
            return [], str(e)

    def batch_import_sheet(self, xls, sheet_name, batch_month=None):
        """导入指定 sheet，xls 可以是 pd.ExcelFile 对象或文件路径"""
        try:
            df = pd.read_excel(xls, sheet_name=sheet_name)
        except Exception as e:
            return 0, 0, 0, 0, [], str(e), []
        # 交给原有的导入逻辑
        return self._batch_import_with_protection(df, batch_month=batch_month)

    def _batch_import_with_protection(self, df, batch_month=None):
        """导入 DataFrame 并检查每个客户的撞客户风险"""
        # 先正常导入
        s, d, u, e, err, imported_ids = self.batch_import_customers(df, batch_month=batch_month)
        # 再对导入的每行跑保护检查
        all_warnings = []
        for _, row in df.iterrows():
            company = str(row.get('company_name', row.get('公司', '')) or '')
            contact = ''
            email = ''
            # 尝试从原始列中提取
            for c_col in ['contact_person', '联系人']:
                if c_col in df.columns:
                    contact = str(row.get(c_col, '') or '')
                    break
            for e_col in ['email', '联系方式']:
                if e_col in df.columns:
                    raw = str(row.get(e_col, '') or '')
                    if '@' in raw:
                        email = raw
                    break
            if company.strip() or contact.strip() or email.strip():
                try:
                    warns = self.check_protection_conflict(company, contact, email)
                    all_warnings.extend(warns)
                except Exception:
                    pass
        return s, d, u, e, all_warnings, err, imported_ids

    def sync_batch_removals(self, batch_month, imported_company_names):
        """将同月客户中未出现在本次导入名单的标记为「不合适」，返回标记数量"""
        if not batch_month or not imported_company_names:
            return 0
        try:
            conn = self.get_connection()
            df = pd.read_sql("SELECT id, company_name FROM customers WHERE batch_month = ?",
                             conn, params=(batch_month,))
            if df.empty:
                conn.close()
                return 0
            cursor = conn.cursor()
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            count = 0
            for _, row in df.iterrows():
                cname = str(row['company_name']).strip().lower()
                if cname and cname not in imported_company_names:
                    cursor.execute("""
                        UPDATE customers SET development_status = '不合适', updated_at = ? WHERE id = ?
                    """, (now, row['id']))
                    cursor.execute("""
                        INSERT INTO follow_up_timeline (customer_id, event_type, event_content)
                        VALUES (?, ?, ?)
                    """, (row['id'], '状态变更',
                          '导入同步：该客户未出现在本月表格中，已标记为不合适'))
                    count += 1
            conn.commit()
            conn.close()
            return count
        except Exception:
            return 0

    def get_all_knowledge(self):
        try:
            conn = self.get_connection()
            df = pd.read_sql("SELECT * FROM knowledge_base ORDER BY created_at DESC", conn)
            conn.close()
            return df, None
        except Exception as e:
            return pd.DataFrame(), str(e)

    def backup_data(self, backup_path):
        """导出所有数据到Excel备份文件（每个表一个sheet）"""
        try:
            conn = self.get_connection()
            os.makedirs(os.path.dirname(backup_path) or '.', exist_ok=True)

            tables = {
                'customers': "SELECT * FROM customers ORDER BY id",
                'co_worker_customers': "SELECT * FROM co_worker_customers ORDER BY id",
                'team_members': "SELECT * FROM team_members ORDER BY id",
                'email_templates': "SELECT * FROM email_templates ORDER BY id",
                'email_history': "SELECT * FROM email_history ORDER BY id",
                'follow_up_timeline': "SELECT * FROM follow_up_timeline ORDER BY id",
                'system_settings': "SELECT * FROM system_settings ORDER BY id",
                'knowledge_base': "SELECT * FROM knowledge_base ORDER BY id",
            }

            with pd.ExcelWriter(backup_path, engine='openpyxl') as writer:
                for sheet_name, query in tables.items():
                    df = pd.read_sql(query, conn)
                    if df.empty:
                        cursor = conn.cursor()
                        cursor.execute(f"PRAGMA table_info({sheet_name})")
                        columns = [row[1] for row in cursor.fetchall()]
                        pd.DataFrame(columns=columns).to_excel(writer, sheet_name=sheet_name, index=False)
                    else:
                        df.to_excel(writer, sheet_name=sheet_name, index=False)

            conn.close()
            return True, None
        except Exception as e:
            return False, str(e)

    def restore_data(self, backup_path):
        """从Excel备份恢复所有数据（全量替换，多sheet）"""
        try:
            xls = pd.ExcelFile(backup_path, engine='openpyxl')
            required_sheets = {'customers', 'email_history', 'follow_up_timeline'}
            missing = required_sheets - set(xls.sheet_names)
            if missing:
                return False, f"备份文件格式无效：缺少sheet {', '.join(sorted(missing))}"

            conn = self.get_connection()
            cursor = conn.cursor()

            customers_df = pd.read_excel(xls, sheet_name='customers')
            email_history_df = pd.read_excel(xls, sheet_name='email_history') if 'email_history' in xls.sheet_names else pd.DataFrame()
            timeline_df = pd.read_excel(xls, sheet_name='follow_up_timeline') if 'follow_up_timeline' in xls.sheet_names else pd.DataFrame()
            templates_df = pd.read_excel(xls, sheet_name='email_templates') if 'email_templates' in xls.sheet_names else pd.DataFrame()
            settings_df = pd.read_excel(xls, sheet_name='system_settings') if 'system_settings' in xls.sheet_names else pd.DataFrame()

            if customers_df.empty:
                return False, "备份文件中「客户」数据为空，无法恢复"

            def get_valid_columns(table_name):
                cursor.execute(f"PRAGMA table_info({table_name})")
                return [row[1] for row in cursor.fetchall()]

            cust_valid = get_valid_columns('customers')
            email_valid = get_valid_columns('email_history')
            timeline_valid = get_valid_columns('follow_up_timeline')
            tpl_valid = get_valid_columns('email_templates')
            settings_valid = get_valid_columns('system_settings')

            cursor.execute("DELETE FROM email_history")
            cursor.execute("DELETE FROM follow_up_timeline")
            cursor.execute("DELETE FROM email_templates")
            cursor.execute("DELETE FROM system_settings")
            cursor.execute("DELETE FROM customers")

            def row_to_dict(row, valid_columns):
                data = {}
                for col in valid_columns:
                    if col in row.index:
                        v = row[col]
                        data[col] = None if pd.isna(v) else (v.item() if hasattr(v, 'item') else v)
                    else:
                        data[col] = None
                return data

            if not settings_df.empty:
                for _, row in settings_df.iterrows():
                    d = row_to_dict(row, settings_valid)
                    key = d.get('setting_key')
                    value = d.get('setting_value')
                    if key:
                        cursor.execute(
                            "INSERT OR REPLACE INTO system_settings (setting_key, setting_value) VALUES (?, ?)",
                            (key, value)
                        )

            # 恢复：私海名单
            coworker_df = pd.read_excel(xls, sheet_name='co_worker_customers') if 'co_worker_customers' in xls.sheet_names else pd.DataFrame()
            coworker_valid = get_valid_columns('co_worker_customers')
            cursor.execute("DELETE FROM co_worker_customers")
            if not coworker_df.empty:
                for _, row in coworker_df.iterrows():
                    d = row_to_dict(row, coworker_valid)
                    if not d.get('co_worker_name'):
                        continue
                    cursor.execute(
                        "INSERT INTO co_worker_customers (co_worker_name, company_name, contact_person, email, notes, last_result) VALUES (?, ?, ?, ?, ?, ?)",
                        (d['co_worker_name'], d.get('company_name'), d.get('contact_person'), d.get('email'), d.get('notes'), d.get('last_result'))
                    )

            # 恢复：团队成员
            member_df = pd.read_excel(xls, sheet_name='team_members') if 'team_members' in xls.sheet_names else pd.DataFrame()
            member_valid = get_valid_columns('team_members')
            cursor.execute("DELETE FROM team_members")
            if not member_df.empty:
                for _, row in member_df.iterrows():
                    d = row_to_dict(row, member_valid)
                    name = d.get('name')
                    if name:
                        cursor.execute("INSERT INTO team_members (name) VALUES (?)", (name,))

            # 恢复：知识库
            kb_df = pd.read_excel(xls, sheet_name='knowledge_base') if 'knowledge_base' in xls.sheet_names else pd.DataFrame()
            kb_valid = get_valid_columns('knowledge_base')
            cursor.execute("DELETE FROM knowledge_base")
            if not kb_df.empty:
                for _, row in kb_df.iterrows():
                    d = row_to_dict(row, kb_valid)
                    if d.get('title'):
                        cursor.execute(
                            "INSERT INTO knowledge_base (category, title, content) VALUES (?, ?, ?)",
                            (d.get('category'), d['title'], d.get('content'))
                        )

            if not templates_df.empty:
                for _, row in templates_df.iterrows():
                    d = row_to_dict(row, tpl_valid)
                    name = d.get('name')
                    if not name:
                        continue
                    cursor.execute(
                        "INSERT INTO email_templates (name, category, subject, content) VALUES (?, ?, ?, ?)",
                        (name, d.get('category'), d.get('subject'), d.get('content'))
                    )

            restored_count = 0
            for _, row in customers_df.iterrows():
                d = row_to_dict(row, cust_valid)
                if not str(d.get('company_name', '') or '').strip():
                    continue
                fields = [f for f in cust_valid if f in d]
                values = [d[f] for f in fields]
                placeholders = ', '.join(['?' for _ in fields])
                cursor.execute(
                    f"INSERT INTO customers ({', '.join(fields)}) VALUES ({placeholders})",
                    values
                )
                restored_count += 1

            if not timeline_df.empty:
                for _, row in timeline_df.iterrows():
                    d = row_to_dict(row, timeline_valid)
                    cid = d.get('customer_id')
                    etype = d.get('event_type')
                    if cid is None or not etype:
                        continue
                    cursor.execute(
                        "INSERT INTO follow_up_timeline (customer_id, event_type, event_content) VALUES (?, ?, ?)",
                        (cid, etype, d.get('event_content'))
                    )

            if not email_history_df.empty:
                for _, row in email_history_df.iterrows():
                    d = row_to_dict(row, email_valid)
                    cid = d.get('customer_id')
                    if cid is None:
                        continue
                    cursor.execute(
                        "INSERT INTO email_history (customer_id, version, email_subject, email_content) VALUES (?, ?, ?, ?)",
                        (cid, d.get('version', 1), d.get('email_subject'), d.get('email_content'))
                    )

            conn.commit()
            conn.close()

            parts = [f"客户 {restored_count} 条"]
            restored_emails = len(email_history_df) if not email_history_df.empty else 0
            restored_tl = len(timeline_df) if not timeline_df.empty else 0
            restored_tpls = len(templates_df) if not templates_df.empty else 0
            if restored_emails:
                parts.append(f"邮件 {restored_emails} 条")
            if restored_tl:
                parts.append(f"跟进记录 {restored_tl} 条")
            if restored_tpls:
                parts.append(f"模板 {restored_tpls} 条")

            return True, f"恢复完成：{', '.join(parts)}"
        except Exception as e:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
            return False, f"恢复失败：{str(e)}"
