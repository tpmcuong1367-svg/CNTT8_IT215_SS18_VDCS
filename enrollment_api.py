from datetime import datetime
from typing import List

from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import create_engine,Column,Integer,String,DateTime,ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session

DATABASE_URL = "mysql+pymysql://username:password@localhost:3306/training_center"

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False) 

    enrollments = relationship(
        "Enrollment",
        back_populates="student",
    )


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    max_students = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False) 

    enrollments = relationship(
        "Enrollment",
        back_populates="course",
    )


class Enrollment(Base):
    __tablename__ = "enrollments"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    enrolled_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    student = relationship("Student", back_populates="enrollments")
    course = relationship("Course", back_populates="enrollments")


Base.metadata.create_all(bind=engine)


class EnrollmentCreate(BaseModel):
    student_id: int
    course_id: int


class EnrollmentResponse(BaseModel):
    id: int
    student_id: int
    course_id: int
    enrolled_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CourseBrief(BaseModel):
    id: int
    name: str
    model_config = ConfigDict(from_attributes=True)


class StudentCoursesResponse(BaseModel):
    student_id: int
    full_name: str
    courses: List[CourseBrief]

app = FastAPI(title="Course Enrollment API")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.post(
    "/enrollments",
    response_model=EnrollmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_enrollment(
    data: EnrollmentCreate,
    db: Session = Depends(get_db),
):
    student = (
        db.query(Student)
        .filter(Student.id == data.student_id)
        .first()
    )
    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Sinh viên không tồn tại",
        )

    course = (
        db.query(Course)
        .filter(Course.id == data.course_id)
        .first()
    )
    if course is None:
        raise HTTPException(
            status_code=404,
            detail="Khóa học không tồn tại",
        )

    if student.status != "ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Sinh viên đã ngừng học, không thể đăng ký khóa học",
        )
    if course.status != "OPEN":
        raise HTTPException(
            status_code=400,
            detail="Khóa học đã đóng, không thể đăng ký",
        )

    existing_enrollment = (
        db.query(Enrollment)
        .filter(
            Enrollment.student_id == data.student_id,
            Enrollment.course_id == data.course_id,
        )
        .first()
    )
    if existing_enrollment is not None:
        raise HTTPException(
            status_code=400,
            detail="Sinh viên đã đăng ký khóa học này rồi",
        )

    current_count = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == data.course_id)
        .count()
    )
    if current_count >= course.max_students:
        raise HTTPException(
            status_code=400,
            detail="Khóa học đã đủ số lượng sinh viên",
        )
    enrollment = Enrollment(
        student_id=data.student_id,
        course_id=data.course_id,
        enrolled_at=datetime.utcnow(),
    )
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)

    return enrollment


@app.get(
    "/students/{student_id}/courses",
    response_model=StudentCoursesResponse,
)
def get_student_courses(
    student_id: int,
    db: Session = Depends(get_db),
):
    student = (
        db.query(Student)
        .filter(Student.id == student_id)
        .first()
    )
    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Sinh viên không tồn tại",
        )

    courses = (
        db.query(Course)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .filter(Enrollment.student_id == student_id)
        .all()
    )

    return {
        "student_id": student.id,
        "full_name": student.full_name,
        "courses": courses,
    }
