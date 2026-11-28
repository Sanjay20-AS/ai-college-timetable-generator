# 🎓 Intelligent Timetable Scheduler

> AI-powered college timetable generation system using Google OR-Tools CP-SAT optimization

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18+-61dafb.svg)](https://reactjs.org/)
[![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-orange.svg)](https://developers.google.com/optimization)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## ✨ Features

### 🚀 Core Capabilities
- **Concurrent Multi-Year Scheduling**: Generates timetables for II, III, and IV Year simultaneously (126 total slots)
- **Atomic Block Constraints**: LAB sessions (P5-P6) and PROJ/CAPSTONE (P6-P7) scheduled as continuous blocks
- **Zero Faculty Conflicts**: Guaranteed no double-booking across all years
- **Smart Dispersion**: Maximum 1 session per subject per day prevents student fatigue
- **Dynamic Workload Balancing**: Faculty hours automatically balanced (8-20 hours/week)
- **Semester Tracking**: Odd/even semester display with academic year tracking

### ⚡ Performance
- **4.3x Faster**: Optimized from 593.9s → 138.0s (~2.3 minutes)
- **47% Fewer Variables**: Reduced from 90K → 48K variables
- **OPTIMAL Solutions**: Consistently achieves optimal status, not just feasible
- **Scalable**: Can handle additional years with similar performance

### 🎯 Constraint System
- ✅ Subject quotas (exact sessions per week)
- ✅ Faculty/room non-double-booking
- ✅ Subject dispersion (max 1/day)
- ✅ Atomic blocks (LAB, PROJ, CAPSTONE)
- ✅ Faculty workload limits
- ✅ Room capacity matching
- ✅ Time slot availability

## 🏗️ Architecture

### Backend Stack
- **Framework**: FastAPI (Python 3.11+)
- **Database**: PostgreSQL
- **Solver**: Google OR-Tools CP-SAT
- **ORM**: SQLAlchemy 2.0
- **Validation**: Pydantic

### Frontend Stack
- **Framework**: React 18 + TypeScript
- **Styling**: Custom CSS with responsive design
- **Icons**: Lucide React
- **State Management**: React Hooks

### Optimization Engine
```
Solver: CP-SAT (Constraint Programming - Satisfiability)
Variables: 48,222
Constraints: ~1,988 hard constraints
Time Limit: 120 seconds
Workers: 8 parallel search threads
```

## 📊 Performance Metrics

| Metric | Before Optimization | After Optimization | Improvement |
|--------|-------------------|-------------------|-------------|
| **Execution Time** | 593.9s (~10 min) | 138.0s (~2.3 min) | **4.3x faster** |
| **Variables** | 90,558 | 48,222 | **47% reduction** |
| **Memory** | High | Moderate | **~50% reduction** |
| **Status** | OPTIMAL | OPTIMAL | **Maintained** |

## 🚦 Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL 14+

### Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure database
# Edit .env file with your PostgreSQL credentials

# Seed database and generate timetable
python seed.py

# Start API server
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

Access the application at `http://localhost:5173`

## 📖 Usage

### Generate Timetables

```bash
cd backend
python seed.py
```

This will:
1. Reset the database
2. Create departments, faculty, subjects, rooms
3. Generate optimized timetables for all 3 years
4. Validate all constraints
5. Display generation statistics

### Verify Constraints

```bash
# Check faculty overlaps
python verify_overlap.py

# Verify subject dispersion
python verify_dispersion.py

# Check atomic blocks
python verify_atomic_blocks.py
```

### View Timetables

```bash
# Display formatted timetables
python view_timetable.py

# View daily subject mix
python view_daily_mix.py
```

## 🏫 Data Model

### Student Groups (Years)
```python
II Year   - Semester 3 (Odd)  - 42 slots
III Year  - Semester 5 (Odd)  - 42 slots
IV Year   - Semester 7 (Odd)  - 42 slots
```

### Subject Types
- **CORE Theory**: Main academic subjects (4 sessions/week)
- **LAB**: Practical sessions (2 sessions/week, P5-P6 atomic blocks)
- **PROJ/CAPSTONE**: Project work (2-4 sessions/week, P6-P7 atomic blocks)
- **FILLER**: Aptitude, Placement, Seminar, E-Learning, Library

### Time Slots
```
Period 1-2: 09:00-11:00 (Morning)
Break:      11:00-11:15
Period 3-4: 11:15-13:00
Lunch:      13:00-14:00
Period 5-6: 14:00-16:00 (Afternoon - LAB blocks)
Period 7:   16:00-17:00 (Evening)
```

## 🔧 Configuration

### Solver Parameters
```python
# backend/app/scheduler/engine_new.py
solver.parameters.max_time_in_seconds = 120
solver.parameters.num_search_workers = 8
solver.parameters.linearization_level = 2
solver.parameters.symmetry_level = 2
```

### Faculty Workload
```python
# Dynamic calculation
target = total_slots // num_faculty
max_per_faculty = target + 6
# Example: 126 slots / 9 faculty = 14 avg, max = 20
```

## 📁 Project Structure

```
.
├── backend/
│   ├── app/
│   │   ├── api/              # API endpoints
│   │   ├── constraints/      # Constraint validation
│   │   ├── database/         # Database configuration
│   │   ├── models.py         # SQLAlchemy models
│   │   └── scheduler/
│   │       └── engine_new.py # Optimized CP-SAT solver
│   ├── seed.py               # Database seeding
│   ├── verify_overlap.py     # Faculty overlap checker
│   ├── verify_dispersion.py  # Subject dispersion checker
│   └── verify_atomic_blocks.py # Atomic block validator
├── frontend/
│   ├── src/
│   │   ├── components/       # React components
│   │   ├── pages/            # Page components
│   │   ├── types/            # TypeScript types
│   │   └── App.tsx           # Main app component
│   └── package.json
└── README.md
```

## 🧪 Testing & Verification

All verification scripts confirm:
- ✅ **126/126 entries** generated (100% coverage)
- ✅ **Zero faculty conflicts** across all 3 years
- ✅ **All 76 subject-day combinations** verified (no duplicates)
- ✅ **8 LAB blocks + 4 PROJ/CAPSTONE blocks** atomic
- ✅ **Faculty workload** balanced (8-18 hours, within max=20)

## 🎯 Key Optimizations

### 1. Feasible Combos Filtering
- Limited room choices to top 4 per subject
- Reduced variable count by 47%

### 2. Solver Configuration
- Enabled linearization (level 2)
- Enabled symmetry detection (level 2)
- Enabled aggressive presolving

### 3. Simplified Soft Penalties
- Removed room diversity penalties
- Removed category spread penalties
- Lightweight day-wise distribution only

## 📈 Scalability

### Current Capacity
- 3 concurrent years (126 slots)
- 9 faculty members
- 13 rooms (8 lecture halls + 4 labs + 1 library)
- 42 subjects

### Scaling Estimates
- **Add IV Year**: +42 slots, ~180s generation time
- **Add V Year**: +42 slots, ~240s generation time
- **More Faculty**: Linear scaling (10 faculty = 140 slots)

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **Google OR-Tools** for the powerful CP-SAT solver
- **FastAPI** for the excellent Python web framework
- **React** for the frontend framework

## 📧 Contact

Project Link: [https://github.com/yourusername/intelligent-timetable-scheduler](https://github.com/yourusername/intelligent-timetable-scheduler)

---

**Built with ❤️ for efficient academic scheduling**
