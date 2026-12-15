import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

FOLDER = r"Z:\Topnotch Group\Public\Testing APP"


class Handler(FileSystemEventHandler):

    def on_created(self, event):
        print("Created:", event.src_path)

    def on_modified(self, event):
        print("Modified:", event.src_path)

    def on_deleted(self, event):
        print("Deleted:", event.src_path)

    def on_moved(self, event):
        print("Moved:", event.src_path, "->", event.dest_path)


observer = Observer()
observer.schedule(Handler(), FOLDER, recursive=True)
observer.start()

print("Monitoring:", FOLDER)

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()

observer.join()