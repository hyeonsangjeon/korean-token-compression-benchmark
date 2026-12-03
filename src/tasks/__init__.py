"""태스크 정의 + pass/fail 판정기.

우선 도메인은 개발자 도메인 3종: 코드 리뷰 / 테스트 생성 / 디버깅.
각각 한국어와 영어 쌍으로 만든다. 실제 태스크 셋 구축은 "태스크셋·판정기" 단계.
"""

from .base import Judge, JudgeResult, Task, ToolOutput
from .registry import LoadReport, load_tasks

__all__ = ["Judge", "JudgeResult", "Task", "ToolOutput", "LoadReport", "load_tasks"]
