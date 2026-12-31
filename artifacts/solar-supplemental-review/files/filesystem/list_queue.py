import os

for root, dirs, files in os.walk('/filesystem/Queue'):
    for f in files:
        print(os.path.join(root, f))
