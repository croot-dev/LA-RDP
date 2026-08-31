# 이 서비스의 명령. 루트 Makefile 을 «안» 부른다 — 떼어내면 그대로 리포다.
.PHONY: help install run test lint typecheck migrate doctor demo openapi check up down

help:  ## 명령 목록
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:  ## 의존성 설치
	uv sync --extra dev

up:  ## 로컬 의존물(Postgres) 기동
	docker compose up -d postgres

down:  ## 로컬 의존물 정지
	docker compose down

migrate:  ## 스키마 적용 — 배포 전에 이 이미지로 돌린다
	uv run python -m connector migrate

doctor:  ## 의존하는 것에 하나씩 닿아 본다
	uv run python -m connector doctor

demo:  ## 대표 동작을 한 번 보여준다
	uv run python -m connector demo

run:  ## 서비스 기동
	uv run python -m connector serve

test:  ## 전체 검사 — 컨테이너를 스스로 띄운다
	uv run --extra dev pytest -v

lint:  ## ruff
	uv run --extra dev ruff check .
	uv run --extra dev ruff format --check .

typecheck:  ## mypy
	uv run --extra dev mypy src

openapi:  ## 계약 산출물 갱신
	uv run python scripts/export_openapi.py

check: lint typecheck test  ## 커밋 전에 이것 하나
