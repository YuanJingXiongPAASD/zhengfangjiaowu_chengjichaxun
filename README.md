# 正方教务系统学生成绩监控，适用于V9.0

定时查询教务系统成绩，发现新增课程成绩时自动发送邮件通知。首次运行发送全部成绩汇总。
2026.7.15 实测可以使用。

如果存在问题，请发 E-mail 联系 paasd163@163.com。

你的成绩只会在你本地保存，不会上传到任何服务器。
## 功能

- 模拟浏览器登录教务系统，自动填写账号密码
- 点击查询按钮，设置每页显示30条记录
- 提取全部课程成绩（课程名称、成绩、学分、绩点、学年、学期等）
- 首次运行：发送当前全部课程成绩汇总邮件
- 后续每30分钟轮询一次，发现新成绩时邮件通知
- 支持静默时段设置，在指定时间范围内暂停查询（如夜间）
- 基于 jqGrid API 提取数据，按列名取值不受页面列顺序影响
- `known_courses.json` 持久化已知课程，重启不会丢失记录

## 环境要求

- Python 3.9+
- Conda 环境（推荐）：`cjcx`

## 安装

```bash
# 1. 创建并激活 conda 环境
conda create -n cjcx python=3.10 -y
conda activate cjcx

# 2. 安装依赖
pip install -r requirements.txt

# 3. 安装 Chromium 浏览器（首次使用）
playwright install chromium

# Linux 服务器还需安装系统依赖
playwright install-deps chromium
```

## 配置

！！！在项目根目录创建 `.env` 文件！！！否则无法运行

```env
JWC_USERNAME=你的学号
JWC_PASSWORD=你的教务密码
SMTP_USER=你的163邮箱
SMTP_PASSWORD=你的SMTP授权码
SMTP_SERVER=smtp.163.com
SMTP_PORT=465
RECEIVER_EMAIL=接收通知的邮箱
CHECK_INTERVAL=1800
QUIET_START=23:00
QUIET_END=07:00
```

| 配置项 | 说明 |
|--------|------|
| `JWC_USERNAME` | 教务系统登录账号 |
| `JWC_PASSWORD` | 教务系统登录密码 |
| `SMTP_USER` | 发件邮箱地址（163） |
| `SMTP_PASSWORD` | SMTP 授权码（非邮箱密码） |
| `SMTP_SERVER` | SMTP 服务器，默认 `smtp.163.com` |
| `SMTP_PORT` | SMTP 端口，163 用 `465`（SSL） |
| `RECEIVER_EMAIL` | 通知接收邮箱 |
| `CHECK_INTERVAL` | 查询间隔（秒），默认 `1800`（30分钟） |
| `QUIET_START` | 静默开始时间（北京时间），格式 `HH:MM`，如 `23:00` |
| `QUIET_END` | 静默结束时间（北京时间），格式 `HH:MM`，如 `07:00` |

## 项目结构

```
cjcx/
├── monitor.py          # 主程序（全部逻辑）
├── requirements.txt    # Python 依赖
├── .env.example        # 环境变量模板（可提交）
├── .env                # 环境变量（不提交，手动创建）
├── .gitignore          # Git 忽略规则
├── known_courses.json  # 已知课程缓存（自动生成）
└── monitor.log         # 运行日志（自动生成）
```

## 使用方法

```bash
# 激活环境
conda activate cjcx

# 运行
python monitor.py
```

### 运行流程

1. **启动浏览器** → 无头模式（headless），无需图形界面
2. **自动登录** → 填写账号密码，点击登录
3. **自动查询** → 设置每页30条，点击查询
4. **提取数据** → 通过 jqGrid API 按列名抓取
5. **发送邮件** → 首次汇总全部成绩，后续仅通知新增课程
6. **定时循环** → 每30分钟重复步骤 3-5

## 邮件示例

**首次汇总：**

> 📋 当前全部课程成绩汇总（42 门）
>
> | # | 课程名称 | 成绩 | 学分 | 绩点 | 学年 | 学期 |
> |---|---------|------|------|------|------|------|
> | 1 | 高等数学 | 85 | 4.0 | 3.5 | 2024-2025 | 1 |

**新增通知：**

> 🆕 新增 2 门课程成绩
>
> 检测到 **2 门** 新课程成绩：……

## License

MIT
