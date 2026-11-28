from collections import Counter
from app.database.database import SessionLocal
from app import models

db = SessionLocal()
version = (db.query(models.TimetableVersion)
           .filter(models.TimetableVersion.status == models.TimetableStatusEnum.PUBLISHED)
           .order_by(models.TimetableVersion.created_at.desc()).first())
entries = db.query(models.TimetableEntry).filter_by(timetable_version_id=version.id).all()
subjects = {s.id: s for s in db.query(models.Subject)}
groups = {g.id: g for g in db.query(models.StudentGroup)}

counts = Counter((e.student_group_id, e.subject_id) for e in entries)
for (gid, sid), n in sorted(counts.items(), key=lambda kv: (groups[kv[0][0]].name, subjects[kv[0][1]].code)):
    sub = subjects[sid]
    flag = "" if n == sub.sessions_per_week else "   <-- MISMATCH"
    print(f"{groups[gid].name:9} {sub.code:12} placed={n:2} required={sub.sessions_per_week}{flag}")

for label, keyfn in [("faculty", lambda e: e.faculty_id),
                     ("room", lambda e: e.room_id),
                     ("group", lambda e: e.student_group_id)]:
    c = Counter((keyfn(e), e.slot_id) for e in entries)
    print(f"{label} double-bookings:", sum(1 for n in c.values() if n > 1))