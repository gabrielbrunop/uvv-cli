"""Distinct identifier types for the UVV portal and Moodle domains."""

from typing import NewType

EnrollmentId = NewType("EnrollmentId", str)
SubjectCode = NewType("SubjectCode", str)
MessageId = NewType("MessageId", str)
BlogToken = NewType("BlogToken", str)
PostId = NewType("PostId", str)
MoodleToken = NewType("MoodleToken", str)
MoodleCourseId = NewType("MoodleCourseId", int)
MoodleEventId = NewType("MoodleEventId", int)
MoodleModuleId = NewType("MoodleModuleId", str)
MoodleNotificationId = NewType("MoodleNotificationId", int)
BillKey = NewType("BillKey", str)
ExamId = NewType("ExamId", str)
