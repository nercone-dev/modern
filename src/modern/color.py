from typing import Union

class Color:
    FOREGROUND_CODES = {
        "black": 30, "red": 31, "green": 32, "yellow": 33, "blue": 34, "magenta": 35, "cyan": 36,
        "white": 37, "bright_gray": 37, "light_gray": 37,
        "bright_black": 90, "gray": 90, "grey": 90,
        "bright_red": 91, "bright_green": 92, "bright_yellow": 93, "bright_blue": 94,
        "bright_magenta": 95, "bright_cyan": 96, "bright_white": 97,
    }

    BACKGROUND_CODES = {
        "black": 40, "red": 41, "green": 42, "yellow": 43, "blue": 44, "magenta": 45, "cyan": 46,
        "white": 47, "bright_gray": 47, "bright_grey": 47, "light_gray": 47, "light_grey": 47,
        "bright_black": 100, "gray": 100, "grey": 100,
        "bright_red": 101, "bright_green": 102, "bright_yellow": 103, "bright_blue": 104,
        "bright_magenta": 105, "bright_cyan": 106, "bright_white": 107,
    }

    def __init__(self, color: Union[str, "Color"] = "default", background: bool = False) -> None:
        if isinstance(color, str):
            if color.startswith("\033"):
                self.color = color
            elif color.isdecimal():
                self.color = Color.from_code(color).color
            else:
                self.color = Color.from_name(color, background=background).color
        elif isinstance(color, Color):
            self.color = color.color

    def __str__(self) -> str:
        return self.color

    def __add__(self, other: Union[str, "Color"]) -> "Color":
        return Color(str(self) + str(other))

    @staticmethod
    def from_code(color_code: Union[int, str] = 0) -> "Color":
        return Color(f"\033[{color_code}m")

    @staticmethod
    def from_name(name: str = "default", background: bool = False) -> "Color":
        """The color of the name, or the default color for a name that is not one."""
        name = name.strip().lower()
        if name == "reset":
            return Color.from_code(0)
        elif name == "default":
            return Color.from_code(49 if background else 39)
        elif name == "bold":
            return Color.from_code(1)
        elif name == "underline":
            return Color.from_code(4)
        else:
            codes = Color.BACKGROUND_CODES if background else Color.FOREGROUND_CODES
            return Color.from_code(codes[name]) if name in codes else Color()
