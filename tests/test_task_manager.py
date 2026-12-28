from backend.task_manager import TaskManager


def test_cleanup_never_evicts_running_tasks():
    manager = TaskManager()
    manager.MAX_TASKS = 3

    running = manager.create()
    manager.update(running.id, "rendering", 50)

    finished = [manager.create() for _ in range(5)]
    for task in finished:
        manager.finish(task.id, {})

    # create() triggers cleanup while the job above is still streaming.
    manager.create()

    assert manager.get(running.id) is not None
    assert manager.get(running.id).status == "running"


def test_cleanup_keeps_running_even_when_older_than_ttl():
    manager = TaskManager()
    manager.TASK_TTL = 0
    running = manager.create()
    manager.update(running.id, "rendering", 50)
    running.created -= 60

    manager.create()

    assert manager.get(running.id) is not None


def test_cleanup_drops_old_finished_tasks():
    manager = TaskManager()
    manager.TASK_TTL = 10
    old = manager.create()
    manager.finish(old.id, {})
    old.created -= 60

    manager.create()

    assert manager.get(old.id) is None
