import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from main import app
from database.database import Base, get_db

# 1. 创建独立的测试数据库，与本地开发的 todo.db 隔离
SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///./test_todo.db"
engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# 把接口原本依赖的 get_db 替换成测试专用的 override_get_db
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


# 2. Fixture：每次跑测试前建表，跑完后删库清理
@pytest.fixture(autouse=True)
def setup_and_teardown():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("./test_todo.db"):
        os.remove("./test_todo.db")


# 3. 正式接口测试用例
def test_read_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to the Enhanced FastAPI Todo App!"}


def test_create_and_read_todo():
    # 创建一条 Todo
    create_resp = client.post(
        "/todos/",
        json={"title": "学习 CI/CD", "description": "完成第一个 PR 自动测试"},
    )
    assert create_resp.status_code == 200
    data = create_resp.json()
    assert data["title"] == "学习 CI/CD"
    assert data["status"] == "pending"
    todo_id = data["id"]

    # 查询这条 Todo
    get_resp = client.get(f"/todos/{todo_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == todo_id


def test_read_nonexistent_todo_returns_404():
    # 反例测试：查询不存在的 ID 必须返回 404
    response = client.get("/todos/99999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Todo not found"


def test_update_and_delete_todo():
    # 先创建
    create_resp = client.post("/todos/", json={"title": "待更新任务"})
    todo_id = create_resp.json()["id"]

    # 更新状态
    update_resp = client.put(f"/todos/{todo_id}", json={"status": "done"})
    assert update_resp.status_code == 200
    assert update_resp.json()["status"] == "done"

    # 删除
    del_resp = client.delete(f"/todos/{todo_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"detail": "Todo deleted"}

    # 再查一次应该不存在了
    assert client.get(f"/todos/{todo_id}").status_code == 404