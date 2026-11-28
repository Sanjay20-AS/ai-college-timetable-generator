#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'backend'))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app import models
from app.database import DATABASE_URL

engine = create_engine(DATABASE_URL)
models.Base.metadata.create_all(engine)

with Session(engine) as db:
    print(f'Subjects: {db.query(models.Subject).count()}')
    print(f'Faculties: {db.query(models.Faculty).count()}')
    print(f'Groups: {db.query(models.StudentGroup).count()}')
    print(f'TimeSlots: {db.query(models.TimeSlot).count()}')
    print(f'Rooms: {db.query(models.Room).count()}')
    print(f'FacultySubjects: {db.query(models.FacultySubject).count()}')
    print(f'GroupSubjects: {db.query(models.StudentGroupSubject).count()}')
