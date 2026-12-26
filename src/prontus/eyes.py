"""Reads the words in a picture of a window, on this Mac, with Apple's own text recognition.

Games, design tools and some old apps do not say what buttons they have. Their words can still be read, with the place each one
is at, so they can be found and clicked like any other control. Needs the Screen Recording permission. Nothing leaves the Mac.
"""

from __future__ import annotations

from prontus.types import Element, Rect


def place(box: tuple[float, float, float, float], window: Rect) -> Rect:
    """From Apple's 0 to 1, counted from the bottom left, to screen points from the top left."""
    x, y, w, h = box
    return Rect(window.x + x * window.w, window.y + (1 - y - h) * window.h, w * window.w, h * window.h)


def inside(box: tuple[float, float, float, float], part: tuple | None) -> tuple[float, float, float, float]:
    """Places found in a piece of the picture are counted from that piece."""
    if part is None:
        return box
    x, y, w, h = part
    return x + box[0] * w, (1 - y - h) + box[1] * h, box[2] * w, box[3] * h


def grey(image, wide: int, high: int) -> bytes:
    """The picture as wide x high grey spots, from the top left."""
    import Quartz

    room = bytearray(wide * high)
    canvas = Quartz.CGBitmapContextCreate(room, wide, high, 8, wide, Quartz.CGColorSpaceCreateDeviceGray(), Quartz.kCGImageAlphaNone)
    Quartz.CGContextSetInterpolationQuality(canvas, Quartz.kCGInterpolationLow)
    Quartz.CGContextDrawImage(canvas, ((0, 0), (wide, high)), image)
    return bytes(room)


def jpeg(image, wide: int, high: int, quality: float = 0.75) -> bytes:
    import Quartz
    from Foundation import NSMutableData

    canvas = Quartz.CGBitmapContextCreate(None, wide, high, 8, 0, Quartz.CGColorSpaceCreateDeviceRGB(), Quartz.kCGImageAlphaNoneSkipLast)
    Quartz.CGContextSetInterpolationQuality(canvas, Quartz.kCGInterpolationHigh)
    Quartz.CGContextDrawImage(canvas, ((0, 0), (wide, high)), image)
    data = NSMutableData.data()
    to = Quartz.CGImageDestinationCreateWithData(data, "public.jpeg", 1, None)
    Quartz.CGImageDestinationAddImage(to, Quartz.CGBitmapContextCreateImage(canvas), {Quartz.kCGImageDestinationLossyCompressionQuality: quality})
    if not Quartz.CGImageDestinationFinalize(to):
        raise ValueError("the picture could not be written")
    return bytes(data)


def load(path: str):
    import Quartz
    from Foundation import NSURL

    source = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(path), None)
    return Quartz.CGImageSourceCreateImageAtIndex(source, 0, None) if source is not None else None


def recognise(image, part: tuple, sure: float = 0.35) -> list[str]:
    """What a picture shows, in a few words, by Apple's own model on this Mac: "dog", "beach", "food"."""
    import Vision

    request = Vision.VNClassifyImageRequest.alloc().init()
    x, y, w, h = part
    request.setRegionOfInterest_(((x, 1 - y - h), (w, h)))
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, {})
    ok, _ = handler.performRequests_error_([request], None)
    found = [(float(r.confidence()), str(r.identifier()).replace("_", " ")) for r in (request.results() or [])] if ok else []
    return [name for score, name in sorted(found, reverse=True)[:4] if score >= sure]


def read(image, window: Rect, first: int = 0, sure: float = 0.4, part: tuple | None = None) -> list[Element]:
    """The words in a picture, each with its place. `part` is the piece to look at, from 0 to 1 and from the top left."""
    import Vision

    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(0)  # the accurate one: about a fifth of a second for a window
    request.setUsesLanguageCorrection_(False)
    if part is not None:
        x, y, w, h = part
        request.setRegionOfInterest_(((x, 1 - y - h), (w, h)))
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, {})
    ok, _ = handler.performRequests_error_([request], None)
    out: list[Element] = []
    for found in (request.results() or []) if ok else []:
        best = found.topCandidates_(1)
        if not best or best[0].confidence() < sure:
            continue
        box = found.boundingBox()
        out.append(Element(first + len(out), "text", str(best[0].string())[:200],
                           place(inside((box.origin.x, box.origin.y, box.size.width, box.size.height), part), window)))
    return out
