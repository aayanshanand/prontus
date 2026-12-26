"""Two ears: which reading counts where they differ. The pairs are what the two models really wrote for the same speech."""

import pytest

from prontus.careful import choose
from prontus.reflex import Reflex
from prontus.types import Snapshot

APPS = ("YouTube", "Claude", "VS Code", "LinkedIn", "Google Chrome", "Notes")
reflex = Reflex([*APPS, "Visual Studio Code"])


def certain(text):
    return bool(reflex.parse(text, Snapshot("")))


@pytest.mark.parametrize("first, second, right", [
    ("Open v eskod", "Open VS Code.", "Open VS Code"),
    ("Write a binary search program in C plus plus", "Write a binary search program in C.", "Write a binary search program in C plus plus"),
    ("Send this mes", "Send this message.", "Send this message"),
    ("wo to linthan end open maee maisejes", "Go to LinkedIn and open my messages.", "Go to LinkedIn and open my messages"),
    ("Smit the code", "Format the code.", "Format the code"),
    ("kal subah nau baje ka alarm lagao", "कल सुबह न मौबजे का अलाम लगाओ", "kal subah nau baje ka alarm lagao"),
    ("volume thoda kam karo", "Volume, 도라, 감, 커로.", "volume thoda kam karo"),
    ("Downloads kholo", "", "Downloads kholo"),
    ("rahul ko message karo ki main late ho jaunga", "राहुल को मैसेज करो कि मैं लेट हो जाऊंगा.", "rahul ko message karo ki main late ho jaunga"),
    ("Pause the video", "Pause the video.", "Pause the video"),
])
def test_the_better_reading_counts(first, second, right):
    assert choose(first, second, APPS, certain).lower() == right.lower()
