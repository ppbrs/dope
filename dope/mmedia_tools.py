"""Utils for creating MP3 and MP4 files."""

import enum
import logging
import pathlib
import subprocess as sp
from dataclasses import dataclass


class FileType(enum.Enum):
    """Type of source or output file."""

    AUDIO = 0
    VIDEO = 1


type TimeArg = str | int
""" E.g., "01:23:16" or 12316."""


@dataclass
class Segment:
    """Information to create an audio or video segment from a larger file."""

    src: pathlib.PosixPath  # Source mp3 or mp4 file path.
    dst: pathlib.PosixPath  # Output file path.
    name: str  # Output file name.
    time_from: TimeArg
    time_to: TimeArg
    dst_type: FileType = FileType.AUDIO  # Output file type.

    DST_NAME_DEFAULT = "_"

    def __init__(
        self,
        src: pathlib.PosixPath,
        dst_dir: pathlib.PosixPath,
        name: str | None,
        time_from_to: tuple[TimeArg, TimeArg],
        dst_type: FileType = FileType.AUDIO,
    ) -> None:
        logger = logging.getLogger(__name__)

        assert isinstance(src, pathlib.PosixPath)
        src = src.expanduser().absolute()
        assert src.exists(), f"'{src}' is not found."
        assert src.is_file(), f"'{src}' is not a file."
        assert src.suffix in {".mp3", ".mp4"}, f"'{src}' is neither mp3 nor mp4."
        self.src = src

        self.dst_type = dst_type

        if dst_dir.exists():
            assert dst_dir.is_dir()
        else:
            dst_dir.mkdir(parents=True)

        assert isinstance(name, str | None)
        if name is None:
            name = self.DST_NAME_DEFAULT
        else:
            assert name, "Output file name cannot be empty."
        match self.dst_type:
            case FileType.AUDIO:
                if not name.endswith(".mp3"):
                    name += ".mp3"
                    logger.warning("Adding '.mp3' suffix to '.../%s/%s'", dst_dir.name, name)
            case FileType.VIDEO:
                if not name.endswith(".mp4"):
                    name += ".mp4"
                    logger.warning("Adding '.mp4' suffix to '.../%s/%s'", dst_dir.name, name)
        self.dst = dst_dir / name

        assert isinstance(time_from_to, tuple)
        assert len(time_from_to) == 2
        assert all(isinstance(x, TimeArg.__value__) for x in time_from_to)
        self.time_from = time_from_to[0]
        self.time_to = time_from_to[1]

    def add_prefix(self, prefix: int | str) -> None:
        """Add a prefix to the output file name of an already created Segment."""
        logger = logging.getLogger(__name__)
        before = self.dst.name
        if isinstance(prefix, int):
            self.dst = self.dst.with_stem(
                f"{prefix:02d}"
                + ("" if self.dst.stem == self.DST_NAME_DEFAULT else f".{self.dst.stem}")
            )
            after = self.dst.name
            logger.debug("Added prefix: '%s' -> '%s'.", before, after)
        else:
            raise NotImplementedError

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

        match self.src.suffix:
            case ".mp3":
                src_type = FileType.AUDIO
            case ".mp4":
                src_type = FileType.VIDEO
            case _:
                raise NotImplementedError

        dst = self.dst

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

        logger.debug(
            "time_from: %d %d %d, %d sec",
            time_from_hh,
            time_from_mm,
            time_from_ss,
            time_from_seconds,
        )
        logger.debug(
            "time_to: %d %d %d, %d sec",
            time_to_hh,
            time_to_mm,
            time_to_ss,
            time_to_seconds,
        )

        time_diff_seconds = time_to_seconds - time_from_seconds

        time_diff_ss = time_diff_seconds % 60
        time_diff_minutes = time_diff_seconds // 60
        time_diff_mm = time_diff_minutes % 60
        time_diff_hh = time_diff_minutes // 60

        assert time_diff_seconds == time_diff_hh * 3600 + time_diff_mm * 60 + time_diff_ss, (
            f"{time_diff_seconds} != {time_diff_hh * 3600 + time_diff_mm * 60 + time_diff_ss}"
        )
        time_diff: str = f"{time_diff_hh:02d}:{time_diff_mm:02d}:{time_diff_ss:02d}"

        logger.info("Segment start %s, end %s, duration %s", time_from, time_to, time_diff)

        proc: sp.CompletedProcess[str]
        #
        # ffmpeg
        # -i input_file
        # -ss start_time
        # -to end_timestamp, or
        #       -t duration
        # -c codec
        #   -c:a audio_codec
        #   -c:v video_codec
        # -y overwrites output files
        #
        cmd = [
            "ffmpeg",
            "-i",
            str(self.src),
            "-ss",
            time_from,
            "-to",
            time_to,
        ]

        if src_type is FileType.VIDEO and self.dst_type is FileType.VIDEO:
            # ffmpeg -ss 00:01:30 -i input.mp4 -to 00:02:00 -c copy output.mp4
            cmd += [
                # "-c",
                # "copy",
                #
                # A cut segment usually turns black because stream copying (-c copy)
                # starts between keyframes (I-frames), leaving the decoder without
                # the reference frames it needs. Re-encode for frame-accurate cuts:
                "-c:v",
                "libx264",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
            ]

        elif src_type is FileType.VIDEO and self.dst_type is FileType.AUDIO:
            cmd += [
                "-vn",  # disable video
                "-c:a",
                "libmp3lame",
                "-q:a",
                "2",
            ]

        elif src_type is FileType.AUDIO and self.dst_type is FileType.AUDIO:
            cmd += [
                "-acodec",
                "copy",  # to instruct FFmpeg to copy the audio stream from
                # the input file directly to the output without re-encoding
            ]
        else:
            raise NotImplementedError

        cmd += [str(dst)]  # output file
        logger.info("CMD: %s", cmd)
        proc = sp.run(
            args=cmd,
            check=True,
            text=True,
            stdout=sp.PIPE,
            stderr=sp.PIPE,
        )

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


def _get_time_parts(time_arg: TimeArg) -> tuple[int, int, int]:
    """Convert time_from or time_to argument to a tuple (hours, minutes, seconds)."""
    assert isinstance(time_arg, TimeArg.__value__)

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

    raise NotImplementedError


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


# def test_segment_constuctor() -> None:

#     src = pathlib.PosixPath(__file__).with_suffix(".mp3")
#     dst_dir = pathlib.PosixPath(__file__).parent

#     segment = Segment(
#         src=src, dst_dir=dst_dir, name="name", time_from_to=(123, 456), type_=FileType.AUDIO
#     )
