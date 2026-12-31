"""Run daily after importing prices. Dry run unless --send is supplied."""
import argparse
import time

import httpx

from app import config, db
from app.services import messages


def run(send=False):
    day = config.today().isoformat()
    with db.connect() as conn:
        conn.execute("DELETE FROM replies WHERE expires<=?", (int(time.time()),))
        users = conn.execute("SELECT f.*, p.language, p.sms_crop FROM preferences p "
                             "JOIN farmers f ON f.id=p.farmer_id WHERE sms_crop IS NOT NULL").fetchall()
    counts = {"eligible": len(users), "submitted": 0, "failed": 0}
    if not send:
        return counts
    if not (config.TWILIO_FROM and config.TWILIO_SID and config.TWILIO_TOKEN):
        raise ValueError("Set TWILIO_SID, TWILIO_TOKEN and TWILIO_FROM")
    for farmer in users:
        key = farmer["id"], day
        with db.connect() as conn:
            # Reserve before contacting the provider to prevent duplicate submissions.
            if not conn.execute("INSERT INTO sms_runs SELECT farmer_id, ?, 'pending' "
                                "FROM preferences WHERE farmer_id=? AND sms_crop=? ON CONFLICT DO NOTHING",
                                (day, farmer["id"], farmer["sms_crop"])).rowcount:
                continue
        try:
            text = messages.quote(farmer, farmer["sms_crop"])
            text = messages.translate(text, "en", farmer["language"])
            messages.send("+91"+farmer["phone"], config.TWILIO_FROM, text+" STOP to cancel.")
            status = "submitted"
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            status = "failed"
        counts[status] += 1
        with db.connect() as conn:
            conn.execute("UPDATE sms_runs SET status=? WHERE farmer_id=? AND day=?", (status, *key))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    db.init()
    result = run(args.send)
    print(result)
    if result["failed"]:
        raise SystemExit(1)
