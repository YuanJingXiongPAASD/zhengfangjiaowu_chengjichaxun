"""
学生成绩变化监控脚本
每30分钟查询一次教务系统，发现新成绩时发送邮件通知。
首次运行发送当前全部课程及成绩汇总。

敏感信息（账号密码等）存放在 .env 文件中，不提交到版本控制。
"""

from __future__ import annotations

import os
import asyncio
import json
import logging
import smtplib
import ssl
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

# ─── 配置 ────────────────────────────────────────────

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

LOGIN_URL = "http://jwglxt.sanxiau.edu.cn/cjcx/cjcx_cxDgXscj.html?gnmkdm=N305005&layout=default"
USERNAME = os.getenv("JWC_USERNAME")
PASSWORD = os.getenv("JWC_PASSWORD")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "1800"))  # 默认30分钟

# 静默时段（北京时间），在此期间暂停自动查询
QUIET_START = os.getenv("QUIET_START", "")   # 格式: "HH:MM"，如 "23:00"
QUIET_END = os.getenv("QUIET_END", "")       # 格式: "HH:MM"，如 "07:00"

# SMTP 邮件配置
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.163.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
RECEIVER_EMAIL = os.getenv("RECEIVER_EMAIL")

# 数据文件 —— 记录已知课程，用于判断是否有新增
DATA_FILE = BASE_DIR / "known_courses.json"

# 每页显示条数
PAGE_SIZE = 30

# ─── 日志 ────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "monitor.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ─── 邮件发送 ────────────────────────────────────────

def send_email(subject: str, body: str):
    """通过 163 SMTP 发送邮件（SSL 465）"""
    if not all([SMTP_SERVER, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, RECEIVER_EMAIL]):
        log.warning("邮件配置不完整，跳过发送")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = RECEIVER_EMAIL
    msg.attach(MIMEText(body, "html", "utf-8"))

    ctx = ssl.create_default_context()
    try:
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=ctx) as s:
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.sendmail(SMTP_USER, RECEIVER_EMAIL, msg.as_string())
        log.info("邮件发送成功 → %s", RECEIVER_EMAIL)
    except Exception as e:
        log.error("邮件发送失败: %s", e)


def build_email_body(new_courses: list[dict], is_initial: bool = False) -> str:
    """组装 HTML 格式邮件"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = ""
    for i, c in enumerate(new_courses, 1):
        rows += f"""
        <tr>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{i}</td>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{c.get('kcmc','')}</td>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{c.get('cj','')}</td>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{c.get('xf','')}</td>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{c.get('jd','')}</td>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{c.get('xnmmc','')}</td>
            <td style="padding:6px 12px;border-bottom:1px solid #eee;">{c.get('xqmmc','')}</td>
        </tr>"""

    if is_initial:
        title = "📋 当前全部课程成绩汇总"
        intro = f"<p>以下是你当前教务系统中的 <strong>全部 {len(new_courses)} 条</strong> 课程成绩记录：</p>"
    else:
        title = f"🆕 新增 {len(new_courses)} 门课程成绩"
        intro = f"<p>检测到 <strong>{len(new_courses)} 门</strong> 新课程成绩：</p>"

    return f"""
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family:'Microsoft YaHei',sans-serif;background:#f5f5f5;padding:20px;">
        <div style="max-width:800px;margin:0 auto;background:#fff;border-radius:8px;padding:24px;box-shadow:0 1px 4px rgba(0,0,0,.1);">
            <h2 style="color:#333;margin-top:0;">{title}</h2>
            <p style="color:#888;font-size:13px;">检测时间：{now}</p>
            {intro}
            <table style="width:100%;border-collapse:collapse;margin-top:12px;">
                <thead>
                    <tr style="background:#f8f9fa;">
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">#</th>
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">课程名称</th>
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">成绩</th>
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">学分</th>
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">绩点</th>
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">学年</th>
                        <th style="padding:8px 12px;text-align:left;border-bottom:2px solid #dee2e6;">学期</th>
                    </tr>
                </thead>
                <tbody>{rows}</tbody>
            </table>
            <hr style="border:none;border-top:1px solid #eee;margin:20px 0;">
            <p style="color:#aaa;font-size:12px;">此邮件由自动化脚本发送，请勿回复。</p>
        </div>
    </body>
    </html>
    """

# ─── 数据持久化 ──────────────────────────────────────

def load_known_courses() -> set:
    """加载已记录的课程标识"""
    if DATA_FILE.exists():
        try:
            items = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            return {item["key"] for item in items}
        except Exception:
            pass
    return set()


def save_known_courses(courses: list[dict]):
    """保存已知课程列表"""
    DATA_FILE.write_text(
        json.dumps(courses, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def make_course_key(course: dict) -> str:
    """用 (课程代码, 课程名称, 成绩) 生成唯一标识"""
    return f"{course.get('kch','')}|{course.get('kcmc','')}|{course.get('cj','')}"


def _in_quiet_period() -> bool:
    """判断当前北京时间是否在静默时段内（跨天支持，如 23:00-07:00）"""
    if not QUIET_START or not QUIET_END:
        return False

    now = datetime.now()  # 脚本运行环境需为北京时间
    start_h, start_m = map(int, QUIET_START.split(":"))
    end_h, end_m = map(int, QUIET_END.split(":"))
    start_minutes = start_h * 60 + start_m
    end_minutes = end_h * 60 + end_m
    now_minutes = now.hour * 60 + now.minute

    if start_minutes < end_minutes:
        # 不跨天：如 01:00-05:00
        return start_minutes <= now_minutes < end_minutes
    else:
        # 跨天：如 23:00-07:00
        return now_minutes >= start_minutes or now_minutes < end_minutes

# ─── 浏览器操作 ──────────────────────────────────────

async def scrape_courses() -> list[dict]:
    """打开浏览器，登录并抓取当前所有课程成绩"""
    log.info("启动浏览器……")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="zh-CN",
        )
        page = await ctx.new_page()

        try:
            # 1. 打开查询页面 → 自动跳转登录页
            log.info("打开查询页面……")
            await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)

            # 等待登录表单加载（教务系统登录页）
            await page.wait_for_timeout(2000)

            # 如果当前是登录页（URL 包含 login 或 出现 #yhm 输入框）
            if await page.locator("#yhm").count() > 0:
                log.info("检测到登录页，填写账号密码……")
                await page.fill("#yhm", USERNAME)
                await page.fill("#mm", PASSWORD)

                # 点击登录按钮
                login_btn = page.locator("#dl")
                await login_btn.click()
                log.info("已提交登录")

                # 等待跳转回查询页面
                await page.wait_for_timeout(3000)

            # 2. 等待查询页面加载
            await page.wait_for_selector("#search_go", timeout=15000)
            log.info("查询页面加载完成")

            # 3. 先设置每页显示30条 (通过点击分页下拉选择30)
            try:
                # 找到分页选择器，通常是 ui-pg-selbox 或类似的
                rows_per_page = page.locator("select.ui-pg-selbox")
                if await rows_per_page.count() > 0:
                    await rows_per_page.select_option(str(PAGE_SIZE))
                    log.info("已设置每页 %s 条", PAGE_SIZE)
                    await page.wait_for_timeout(1500)
            except Exception as e:
                log.warning("设置每页条数失败: %s", e)

            # 4. 点击「查询」按钮
            log.info("点击查询按钮……")
            await page.click("#search_go")
            await page.wait_for_timeout(3000)

            # 5. 等待表格数据加载
            await page.wait_for_selector("#tabGrid tr.jqgrow, #tabGrid .ui-row-ltr", timeout=15000)
            await page.wait_for_timeout(2000)

            # 6. 提取表格数据 —— 优先用 jqGrid API（按列名取，不受列顺序影响）
            courses = await page.evaluate("""
                () => {
                    try {
                        const grid = jQuery('#tabGrid');
                        const data = grid.jqGrid('getRowData');
                        // 先返回原始数据的第一条，用于调试字段名
                        const result = data.map(function(row) {
                            return {
                                _raw: JSON.stringify(row),
                                kch: row.kch || '',
                                kcmc: row.kcmc || '',
                                kcxzmc: row.kcxzmc || '',
                                xf: row.xf || '',
                                cj: row.cj || '',
                                bfzcj: row.bfzcj || '',
                                cjbz: row.cjbz || '',
                                jd: row.jd || '',
                                xfjd: row.xfjd || '',
                                ksxz: row.ksxz || '',
                                xnmmc: row.xnmmc || '',
                                xqmmc: row.xqmmc || '',
                                jsxm: row.jsxm || '',
                                kkbmc: row.kkbmmc || row.kkbmc || '',
                            };
                        });
                        return result;
                    } catch(e) {
                        return [];
                    }
                }
            """)

            if courses:
                log.info("抓取到 %d 条课程记录", len(courses))
                log.info("第一条原始数据: %s", courses[0].get("_raw", ""))
            else:
                log.info("未抓取到数据")

            return courses

        except PlaywrightTimeout as e:
            log.error("操作超时: %s", e)
            return []
        except Exception as e:
            log.error("抓取异常: %s", e)
            import traceback
            traceback.print_exc()
            return []
        finally:
            await browser.close()

# ─── 主循环 ──────────────────────────────────────────

async def main():
    log.info("══════════════════════════════════")
    log.info("学生成绩监控脚本启动")
    log.info("查询间隔: %d 秒 (%d 分钟)", CHECK_INTERVAL, CHECK_INTERVAL // 60)
    if QUIET_START and QUIET_END:
        log.info("静默时段: %s - %s (北京时间)", QUIET_START, QUIET_END)
    log.info("══════════════════════════════════")

    if not USERNAME or not PASSWORD:
        log.error("请在 .env 文件中配置 JWC_USERNAME 和 JWC_PASSWORD")
        return

    # ── 首次运行：发送全部课程汇总 ──
    log.info("🔍 首次查询中……")
    first_courses = await scrape_courses()

    if first_courses:
        # 保存已知课程
        known_keys = set()
        saved = []
        for c in first_courses:
            key = make_course_key(c)
            c["key"] = key
            known_keys.add(key)
            saved.append(c)
        save_known_courses(saved)

        # 发送初始汇总邮件
        body = build_email_body(first_courses, is_initial=True)
        subject = f"📋 当前全部课程成绩汇总 ({len(first_courses)} 门)"
        send_email(subject, body)
        log.info("初始汇总邮件已发送")
    else:
        log.warning("首次抓取未获取到数据，继续监控……")

    # ── 定时循环监控 ──
    while True:
        log.info("⏳ 等待 %d 秒后进行下一次查询……", CHECK_INTERVAL)
        await asyncio.sleep(CHECK_INTERVAL)

        try:
            # 检查静默时段
            if _in_quiet_period():
                log.info("🔇 当前处于静默时段 (%s - %s)，跳过本次查询", QUIET_START, QUIET_END)
                continue

            log.info("🔍 定时查询中……")
            current_courses = await scrape_courses()

            if not current_courses:
                log.warning("本次查询未获取到数据，跳过")
                continue

            known_keys = load_known_courses()
            new_courses = []

            for c in current_courses:
                key = make_course_key(c)
                c["key"] = key
                if key not in known_keys:
                    new_courses.append(c)
                    known_keys.add(key)

            if new_courses:
                log.info("🎉 发现 %d 门新课程！", len(new_courses))
                # 更新本地存储
                all_saved = []
                for c in current_courses:
                    all_saved.append({"key": make_course_key(c), **c})
                save_known_courses(all_saved)

                body = build_email_body(new_courses, is_initial=False)
                subject = f"🆕 新增 {len(new_courses)} 门课程成绩"
                send_email(subject, body)
            else:
                log.info("✅ 无新增课程，当前共 %d 条记录", len(known_keys))

        except Exception as e:
            log.error("监控循环异常: %s", e)
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
