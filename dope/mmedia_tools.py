"""Utils for creating MP3 and MP4 files."""

import enum
import logging
import pathlib
import subprocess as sp
from dataclasses import dataclass


class FileType(enum.Enum):
    AUDIO = 0
    VIDEO = 1


@dataclass
class Segment:
    src: pathlib.PosixPath
    dst: pathlib.PosixPath
    time_from: str | int
    time_to: str | int
    type: FileType = FileType.AUDIO

    def extract(
        self,
        # input_file: pathlib.PosixPath,
        # output_file: pathlib.PosixPath,
        # time_from: str | int,
        # time_to: str | int,
    ) -> None:
        """
        Extract a segment from an MP3/MP4 file.

        """
        logger = logging.getLogger(__name__)

        assert self.src.exists(), f"'{self.src}' is not found."
        assert self.src.is_file(), f"'{self.src}' is not a file."
        assert self.src.suffix in {".mp3", ".mp4"}, f"'{self.src}' is neither mp3 nor mp4."

        match self.src.suffix:
            case ".mp3":
                src_type = FileType.AUDIO
            case ".mp4":
                src_type = FileType.VIDEO
            case _:
                raise NotImplementedError

        assert isinstance(self.dst, pathlib.PosixPath)
        dst = self.dst
        match self.type:
            case FileType.AUDIO:
                if dst.suffix != ".mp3":
                    dst = dst.with_suffix(".mp3")
                    logger.warning("Adding '.mp3' suffix to '%s': '%s'", self.dst.name, dst)
            case FileType.VIDEO:
                if dst.suffix != ".mp4":
                    dst = dst.with_suffix(".mp4")
                    logger.warning("Adding '.mp4' suffix to '%s': '%s'", self.dst.name, dst)

        if not dst.parent.exists():
            logger.warning("'%s' doesn't exist, creating.", dst.parent)
            dst.parent.mkdir(parents=True, exist_ok=True)

        dst.unlink(missing_ok=True)

        time_from_hh, time_from_mm, time_from_ss = _get_time_parts(self.time_from)
        time_to_hh, time_to_mm, time_to_ss = _get_time_parts(self.time_to)

        time_from = f"{time_from_hh:02d}:{time_from_mm:02d}:{time_from_ss:02d}"
        time_to = f"{time_to_hh:02d}:{time_to_mm:02d}:{time_to_ss:02d}"

        time_from_seconds = time_from_ss + 60 * time_from_mm + 3600 * time_from_hh
        time_to_seconds = time_to_ss + 60 * time_to_mm + 3600 * time_to_hh
        assert time_from_seconds < time_to_seconds

        time_diff_seconds = time_to_seconds - time_from_seconds

        time_diff_ss = time_diff_seconds % 60
        time_diff_minutes = time_diff_seconds // 60
        time_diff_mm = time_diff_minutes % 60
        time_diff_hours = time_diff_minutes // 60
        time_diff_hh = time_diff_hours // 3600
        assert time_diff_seconds == time_diff_hh * 3600 + time_diff_mm * 60 + time_diff_ss
        time_diff: str = f"{time_diff_hh:02d}:{time_diff_mm:02d}:{time_diff_ss:02d}"

        logger.info("Segment start %s, end %s, duration %s", time_from, time_to, time_diff)

        if src_type is FileType.VIDEO and self.type is FileType.VIDEO:
            # ffmpeg -ss 00:01:30 -i input.mp4 -to 00:02:00 -c copy output.mp4

            proc: sp.CompletedProcess[str] = sp.run(
                [
                    "ffmpeg",
                    "-ss",
                    time_from,
                    "-i",
                    str(self.src),
                    "-to",
                    time_to,
                    "-c",
                    "copy",
                    str(dst),
                ],
                text=True,
                stdout=sp.PIPE,
                stderr=sp.PIPE,
            )

        elif src_type is FileType.VIDEO and self.type is FileType.AUDIO:
            # ffmpeg -ss 00:01:30 -to 00:02:15 -i input.mp4 -vn -c:a libmp3lame -q:a 2 output.mp3

            proc: sp.CompletedProcess[str] = sp.run(
                [
                    "ffmpeg",
                    "-ss",
                    time_from,
                    "-to",
                    time_to,
                    "-i",
                    str(self.src),
                    #
                    "-vn",
                    "-c:a",
                    "libmp3lame",
                    "-q:a",
                    "2",
                    str(dst),
                ],
                text=True,
                stdout=sp.PIPE,
                stderr=sp.PIPE,
            )

        elif src_type is FileType.AUDIO and self.type is FileType.AUDIO:
            proc: sp.CompletedProcess[str] = sp.run(
                [
                    "ffmpeg",
                    "-ss",
                    time_from,
                    "-to",
                    time_to,
                    "-y",  # overwrite
                    "-i",
                    str(self.src),
                    "-acodec",
                    "copy",  # to instruct FFmpeg to copy the audio stream from the input file directly to the output without re-encoding
                    str(dst),
                ],
                text=True,
                stdout=sp.PIPE,
                stderr=sp.PIPE,
            )

        else:
            raise NotImplementedError

        if proc.returncode:
            logger.warning("ffmpeg returned %d", proc.returncode)
            for line in proc.stdout.splitlines():
                logger.info("stdout: %s", line)
            for line in proc.stderr.splitlines():
                logger.info("stderr: %s", line)
            proc.check_returncode()
        else:
            logger.info("ffmpeg returned 0, '%s' is ready.", dst.name)

        return


def _get_time_parts(time_arg: str | int) -> tuple[int, int, int]:
    """Convert time_from or time_to argument to a tuple (hours, minutes, seconds)."""
    assert isinstance(time_arg, str | int)

    if isinstance(time_arg, str):
        time_arg_parts = tuple(int(x) for x in time_arg.split(":", 3))
        match len(time_arg_parts):
            case 3:
                assert len(time_arg_parts) == 3
                return time_arg_parts
            case 2:
                assert len(time_arg_parts) == 2
                return (0, *time_arg_parts)
            case 1:
                assert len(time_arg_parts) == 1
                return (0, 0, *time_arg_parts)
            case _:
                raise ValueError

    if isinstance(time_arg, int):
        ss = time_arg % 100
        time_arg //= 100
        mm = time_arg % 100
        time_arg //= 100
        hh = time_arg
        return (hh, mm, ss)


# ==================================================================================================
# TESTS
# ==================================================================================================


def test_get_time_parts() -> None:
    """Test _get_time_parts() function."""
    assert _get_time_parts("00:00:00") == (0, 0, 0)
    assert _get_time_parts("03:45:50") == (3, 45, 50)
    assert _get_time_parts("57:58:59") == (57, 58, 59)

    assert _get_time_parts(0) == (0, 0, 0)
    assert _get_time_parts(34550) == (3, 45, 50)
    assert _get_time_parts(9995959) == (999, 59, 59)
