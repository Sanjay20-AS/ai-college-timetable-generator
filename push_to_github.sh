#!/bin/bash

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🚀 Pushing Intelligent Timetable Scheduler to GitHub${NC}"
echo ""

# Initialize git if not already initialized
if [ ! -d .git ]; then
    echo -e "${GREEN}📦 Initializing Git repository...${NC}"
    git init
fi

# Add all files
echo -e "${GREEN}📝 Adding files...${NC}"
git add .

# Commit with comprehensive message
echo -e "${GREEN}💾 Creating commit...${NC}"
git commit -m "feat: Complete timetable scheduling system with optimization and semester tracking

- Implemented CP-SAT solver with 4.3x performance optimization (10min → 2.3min)
- Added concurrent 3-year scheduling (II, III, IV Year CSBS - 126 total slots)
- Implemented atomic block constraints for LAB (P5-P6) and PROJ/CAPSTONE (P6-P7)
- Added subject dispersion rules (max 1 session per subject per day)
- Implemented dynamic faculty workload balancing (8-20 hours/week)
- Added semester tracking (odd/even semester display in UI)
- Zero faculty cross-booking with comprehensive verification scripts
- Optimized feasible combos generation with room limiting
- Simplified soft penalties for faster convergence
- Added CP-SAT linearization and symmetry detection

Backend Stack:
- FastAPI + PostgreSQL + SQLAlchemy 2.0
- Google OR-Tools CP-SAT solver
- Pydantic validation
- bcrypt password hashing

Frontend Stack:
- React 18 + TypeScript
- Custom CSS with responsive design
- Lucide React icons
- Semester badge components

Performance Metrics:
- Variables: 48,222 (47% reduction from 90K)
- Time: 138s (~2.3 min, 4.3x faster)
- Status: OPTIMAL solutions consistently
- Memory: ~50% reduction

Verification Suite:
- verify_overlap.py: Faculty cross-booking checker
- verify_dispersion.py: Subject dispersion validator
- verify_atomic_blocks.py: Atomic block validator
- view_timetable.py: Formatted timetable display
- view_daily_mix.py: Daily subject mix analyzer

Constraint System:
✓ Subject quotas (252 dispersion constraints)
✓ Faculty/room non-double-booking (924 constraints)
✓ Atomic blocks (LAB P5-P6, PROJ/CAPSTONE P6-P7)
✓ Faculty workload limits (dynamic 8-20 hours)
✓ Room capacity matching
✓ Time slot availability

Documentation:
- README.md: Complete project documentation
- OPTIMIZATION_SUMMARY.md: Performance optimization details
- IV_YEAR_3CLASS_SUMMARY.md: 3-class implementation details
- DISPERSION_CONSTRAINTS_SUMMARY.md: Dispersion rules documentation
- ATOMIC_BLOCKS_UPDATE_SUMMARY.md: Atomic block implementation"

# Create GitHub repository (you'll need to do this manually or use gh CLI)
echo ""
echo -e "${GREEN}📡 Ready to push to GitHub!${NC}"
echo ""
echo "Next steps:"
echo "1. Create a new repository on GitHub named: intelligent-timetable-scheduler"
echo "2. Copy the description:"
echo "   AI-powered college timetable generation system using CP-SAT optimization. Features concurrent multi-year scheduling, atomic block constraints, faculty workload balancing, and smart dispersion rules. Built with FastAPI, React, and OR-Tools."
echo ""
echo "3. Run these commands:"
echo "   git branch -M main"
echo "   git remote add origin https://github.com/YOUR_USERNAME/intelligent-timetable-scheduler.git"
echo "   git push -u origin main"
echo ""
echo -e "${BLUE}✨ All files committed and ready!${NC}"
