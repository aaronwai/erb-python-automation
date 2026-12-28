# create an MyContext manager but no name
class MyContext:
    # obj_name.__enter__()
    def __enter__(self):
        print("Entering context")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        print("Exiting context")
        if exc_type:
            print(f"Exception: {exc_val}")
        return True  # Suppresses exception if needed


# Using the custom context manager
# with context as obj_name: 'with' create context manager object (no name) and assign to obj_name
with MyContext() as mc:
    print("Within context")
    x = 1
    print(x)
    # If you want to raise an exception to see handling, uncomment the below line
    # raise ValueError("Something went wrong!")
print(globals())
# ==========================================
# example for file opening
file = open("data.txt", "r")
try:
    data = file.read()
finally:
    file.close()  # Manual cleanup required

# with context version
with open("data.txt", "r") as file:  # Auto-closes file
    data = file.read()
# File is closed here, even if an error occurred
