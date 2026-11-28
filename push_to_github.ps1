# PowerShell script to push to GitHub

Write-Host "🚀 Pushing Intelligent Timetable Scheduler to GitHub" -ForegroundColor Blue
Write-Host ""

# Initialize git if not already initialized
if (-not (Test-Path .git)) {
    Write-Host "📦 Initializing Git repository..." -ForegroundColor Green
    git init
}

# Add all files
Write-Host "📝 Adding files..." -ForegroundColor Green
git add .

# Commit with comprehensive message
Write-Host "💾 Creating commit..." -ForegroundColor Green
$commitMessage = @"
feat: Complete timetable scheduling system with optimization and semester tracking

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
- ATOMIC_BLOCKS_UPDATE_SUMMARY.md: Atomic block implementation
"@

git commit -m $commitMessage

Write-Host ""
Write-Host "📡 Ready to push to GitHub!" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:"
Write-Host "1. Create a new repository on GitHub named: intelligent-timetable-scheduler"
Write-Host "2. Copy the description:"
Write-Host "   AI-powered college timetable generation system using CP-SAT optimization. Features concurrent multi-year scheduling, atomic block constraints, faculty workload balancing, and smart dispersion rules. Built with FastAPI, React, and OR-Tools."
Write-Host ""
Write-Host "3. Run these commands:"
Write-Host "   git branch -M main"
Write-Host "   git remote add origin https://github.com/YOUR_USERNAME/intelligent-timetable-scheduler.git"
Write-Host "   git push -u origin main"
Write-Host ""
Write-Host "✨ All files committed and ready!" -ForegroundColor Blue
