import re
from flask import Blueprint, request

from ..database import get_connection, rows_to_dicts

monthly_cards_bp = Blueprint("monthly_cards", __name__)

REQUIRED_FIELDS = ["holder_name", "phone", "plate_number", "start_date", "end_date", "fee"]
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")


def _validate_card(data, index):
    errors = []
    row_num = index + 2

    for field in REQUIRED_FIELDS:
        value = data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"第{row_num}行：{field}不能为空")

    if errors:
        return None, errors

    phone = data["phone"].strip()
    if not PHONE_PATTERN.match(phone):
        errors.append(f"第{row_num}行：手机号格式不正确")

    start_date = data["start_date"].strip()
    end_date = data["end_date"].strip()
    if not DATE_PATTERN.match(start_date):
        errors.append(f"第{row_num}行：开始日期格式不正确，应为 YYYY-MM-DD")
    if not DATE_PATTERN.match(end_date):
        errors.append(f"第{row_num}行：结束日期格式不正确，应为 YYYY-MM-DD")
    if not errors and DATE_PATTERN.match(start_date) and DATE_PATTERN.match(end_date):
        if start_date > end_date:
            errors.append(f"第{row_num}行：结束日期不能早于开始日期")

    try:
        fee = float(data["fee"])
        if fee < 0:
            errors.append(f"第{row_num}行：费用不能为负数")
    except (TypeError, ValueError):
        errors.append(f"第{row_num}行：费用必须为数字")
        fee = None

    if errors:
        return None, errors

    return {
        "holder_name": data["holder_name"].strip(),
        "phone": phone,
        "plate_number": data["plate_number"].strip().upper(),
        "start_date": start_date,
        "end_date": end_date,
        "fee": fee,
        "status": data.get("status", "active"),
    }, []


@monthly_cards_bp.get("/", strict_slashes=False)
def list_cards():
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM monthly_cards ORDER BY id DESC").fetchall()
    return {"items": rows_to_dicts(rows)}


@monthly_cards_bp.post("/", strict_slashes=False)
def create_card():
    data = request.get_json() or {}
    required = ["holder_name", "phone", "plate_number", "start_date", "end_date", "fee"]
    if any(not data.get(field) for field in required):
        return {"message": "月卡信息不完整"}, 400

    try:
        with get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO monthly_cards
                    (holder_name, phone, plate_number, start_date, end_date, fee, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["holder_name"],
                    data["phone"],
                    data["plate_number"],
                    data["start_date"],
                    data["end_date"],
                    float(data["fee"]),
                    data.get("status", "active"),
                ),
            )
            row = conn.execute("SELECT * FROM monthly_cards WHERE id = ?", (cur.lastrowid,)).fetchone()
    except Exception as exc:
        if "UNIQUE" in str(exc):
            return {"message": "该车牌已办理月卡"}, 409
        raise

    return dict(row), 201


@monthly_cards_bp.patch("/<int:card_id>")
def update_card(card_id):
    data = request.get_json() or {}
    status = data.get("status")
    if status not in {"active", "expired", "paused"}:
        return {"message": "月卡状态不合法"}, 400

    with get_connection() as conn:
        conn.execute("UPDATE monthly_cards SET status = ? WHERE id = ?", (status, card_id))
        row = conn.execute("SELECT * FROM monthly_cards WHERE id = ?", (card_id,)).fetchone()

    if not row:
        return {"message": "月卡不存在"}, 404
    return dict(row)


@monthly_cards_bp.post("/batch", strict_slashes=False)
def batch_import_cards():
    data = request.get_json() or {}
    items = data.get("items") or []

    if not isinstance(items, list) or len(items) == 0:
        return {"message": "导入数据不能为空"}, 400

    success_count = 0
    failure_count = 0
    failures = []
    success_items = []

    with get_connection() as conn:
        for index, item in enumerate(items):
            validated, errors = _validate_card(item, index)
            if errors:
                failure_count += 1
                failures.append({
                    "row": index + 2,
                    "plate_number": item.get("plate_number", ""),
                    "holder_name": item.get("holder_name", ""),
                    "reasons": errors,
                })
                continue

            plate = validated["plate_number"]
            existing = conn.execute(
                "SELECT id FROM monthly_cards WHERE plate_number = ?",
                (plate,),
            ).fetchone()
            if existing:
                failure_count += 1
                failures.append({
                    "row": index + 2,
                    "plate_number": plate,
                    "holder_name": validated["holder_name"],
                    "reasons": [f"第{index + 2}行：车牌 {plate} 已办理月卡"],
                })
                continue

            try:
                cur = conn.execute(
                    """
                    INSERT INTO monthly_cards
                        (holder_name, phone, plate_number, start_date, end_date, fee, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        validated["holder_name"],
                        validated["phone"],
                        validated["plate_number"],
                        validated["start_date"],
                        validated["end_date"],
                        validated["fee"],
                        validated["status"],
                    ),
                )
                row = conn.execute("SELECT * FROM monthly_cards WHERE id = ?", (cur.lastrowid,)).fetchone()
                success_items.append(dict(row))
                success_count += 1
            except Exception as exc:
                failure_count += 1
                failures.append({
                    "row": index + 2,
                    "plate_number": plate,
                    "holder_name": validated["holder_name"],
                    "reasons": [f"第{index + 2}行：导入失败 - {str(exc)}"],
                })

    return {
        "success_count": success_count,
        "failure_count": failure_count,
        "failures": failures,
        "success_items": success_items,
    }
