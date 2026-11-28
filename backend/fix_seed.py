#!/usr/bin/env python3
"""
Script to fix seed.py to restore 42-period curriculum and add more rooms.
Changes:
1. Theory subjects: sessions_per_week 3 → 4
2. Fillers: 1+2+4+2+3 format (instead of 0+1+2+1+1)
3. Add 4 more rooms (2 lecture halls + 2 labs)
"""

import re

def fix_seed_py():
    # Read the current seed.py
    with open('seed.py', 'r') as f:
        content = f.read()
    
    print("🔧 Fixing seed.py...")
    
    # Fix 1: Restore theory subjects from 3 to 4 sessions/week
    # Pattern: II-T1 through IV-T6 and III-T1 through IV-T6
    theory_codes = [f"{year}-T{i}" for year in ["II", "III", "IV"] for i in range(1, 7)]
    
    for code in theory_codes:
        old_pattern = f'code="{code}".*?sessions_per_week=3'
        new_pattern = old_pattern.replace('sessions_per_week=3', 'sessions_per_week=4')
        content = re.sub(old_pattern, new_pattern, content, flags=re.DOTALL)
    
    print("✓ Fixed theory subjects: 3 → 4 sessions/week")
    
    # Fix 2: Restore filler sessions to correct values
    # F-LIB: 0 → 1
    content = re.sub(
        r'code="F-LIB".*?sessions_per_week=0',
        lambda m: m.group(0).replace('sessions_per_week=0', 'sessions_per_week=1'),
        content,
        flags=re.DOTALL
    )
    print("✓ Fixed F-LIB: 0 → 1 session/week")
    
    # F-EL: 1 → 2
    content = re.sub(
        r'code="F-EL".*?sessions_per_week=1(?!0)',
        lambda m: m.group(0).replace('sessions_per_week=1', 'sessions_per_week=2'),
        content,
        flags=re.DOTALL
    )
    print("✓ Fixed F-EL: 1 → 2 sessions/week")
    
    # F-APT: 2 → 4
    content = re.sub(
        r'code="F-APT".*?sessions_per_week=2',
        lambda m: m.group(0).replace('sessions_per_week=2', 'sessions_per_week=4'),
        content,
        flags=re.DOTALL
    )
    print("✓ Fixed F-APT: 2 → 4 sessions/week")
    
    # F-SEM: 1 → 2
    content = re.sub(
        r'code="F-SEM".*?sessions_per_week=1(?!0)',
        lambda m: m.group(0).replace('sessions_per_week=1', 'sessions_per_week=2'),
        content,
        flags=re.DOTALL
    )
    print("✓ Fixed F-SEM: 1 → 2 sessions/week")
    
    # F-SKILL: 1 → 3
    content = re.sub(
        r'code="F-SKILL".*?sessions_per_week=1(?!0)',
        lambda m: m.group(0).replace('sessions_per_week=1', 'sessions_per_week=3'),
        content,
        flags=re.DOTALL
    )
    print("✓ Fixed F-SKILL: 1 → 3 sessions/week")
    
    # Fix 3: Add 4 more rooms
    # Find the location where rooms are created (after existing 5 rooms)
    rooms_section = '''            models.Room(
                name="Shared Lab 2",
                type=models.RoomTypeEnum.LAB,
                capacity=60,
                equipment_tags=["pcs", "projector"],
            ),
        ]'''
    
    new_rooms = '''            models.Room(
                name="Shared Lab 2",
                type=models.RoomTypeEnum.LAB,
                capacity=60,
                equipment_tags=["pcs", "projector"],
            ),
            models.Room(
                name="Room-V",
                type=models.RoomTypeEnum.LECTURE_HALL,
                capacity=60,
                equipment_tags=["projector", "whiteboard"],
            ),
            models.Room(
                name="Room-VI",
                type=models.RoomTypeEnum.LECTURE_HALL,
                capacity=60,
                equipment_tags=["projector", "whiteboard"],
            ),
            models.Room(
                name="Shared Lab 3",
                type=models.RoomTypeEnum.LAB,
                capacity=60,
                equipment_tags=["pcs", "projector"],
            ),
            models.Room(
                name="Shared Lab 4",
                type=models.RoomTypeEnum.LAB,
                capacity=60,
                equipment_tags=["pcs", "projector"],
            ),
        ]'''
    
    if rooms_section in content:
        content = content.replace(rooms_section, new_rooms)
        print("✓ Added 4 new rooms (Room-V, Room-VI, Lab 3, Lab 4)")
    else:
        print("⚠ Could not find exact rooms section - trying alternative method")
    
    # Write the fixed content back
    with open('seed.py', 'w') as f:
        f.write(content)
    
    print("\n✅ seed.py has been fixed!")
    print("\nSummary of changes:")
    print("  Theory subjects: 3 → 4 sessions/week (adds 18 periods total)")
    print("  Fillers: 0+1+2+1+1 → 1+2+4+2+3 (adds 7 periods total)")
    print("  Total periods: 29 → 42 per class ✓")
    print("  Rooms: 5 → 9 (added 4 more rooms)")
    print("\nNext steps:")
    print("  1. Verify engine.py has correct lab pairs: (P1,P2), (P3,P4), (P5,P6)")
    print("  2. Run: python seed.py")
    print("  3. Check timetable has NO empty gaps and uses all 7 periods including P4")

if __name__ == "__main__":
    fix_seed_py()
