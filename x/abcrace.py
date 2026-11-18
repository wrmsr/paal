"""abcrace.py : test_threads_asking_while_classes_are_registered's body with no JIT - the interpreter alone.
Exit 1 if an answer went from yes back to no, or a registered class still answers no at the end."""
import abc
import sys
import threading
import time


class Shape(abc.ABC):
    pass


class Square(Shape):
    pass


class Blob:
    pass


def is_shape(x):
    return isinstance(x, Shape)


fresh = [type(f'Fresh{i}', (), {}) for i in range(40)]
wrong = []
stop = threading.Event()


def ask():
    registered = set()
    while not stop.is_set():
        if is_shape(Square()) is not True or is_shape(Blob()) is not False or is_shape(7) is not False:
            wrong.append('a stable pair changed its answer')
        for cls in fresh:
            answer = is_shape(cls())
            if answer:
                registered.add(cls)
            elif cls in registered:
                wrong.append(f'{cls.__name__} went back to no')


threads = [threading.Thread(target=ask) for _ in range(4)]
for t in threads:
    t.start()
for cls in fresh:
    time.sleep(0.01)
    Shape.register(cls)
time.sleep(0.05)
stop.set()
for t in threads:
    t.join(timeout=30.0)
final = [c.__name__ for c in fresh if is_shape(c()) is not True]
if wrong or final:
    print('went back:', wrong[:3], 'still no at the end:', final[:3])
    sys.exit(1)
