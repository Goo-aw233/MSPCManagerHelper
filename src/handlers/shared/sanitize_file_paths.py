class SanitizeFilePaths:
    """
    Naming Files, Paths, and Namespaces
    https://learn.microsoft.com/windows/win32/fileio/naming-a-file
    """

    @staticmethod
    def split_multi_paths(paths):
        """Split a raw path string into paths separated by ``|``.

        Accepts an empty input, a single path, or multiple paths.
        Leading and trailing whitespace around each path is removed, and empty
        segments are ignored. Only the paths are separated; their contents are
        not sanitized or resolved. ``|`` is reserved as the delimiter and cannot
        be escaped or used inside a path.

        Args:
            paths: Raw path text, typically read from a GUI entry. Must be a
                string; sequences such as the tuple returned by a multi-select
                dialog must be joined into a string before calling. An empty
                string represents no path.

        Returns:
            list[str]: Non-empty path segments in their original order.

        Raises:
            TypeError: If paths is not a string.
        """
        if not isinstance(paths, str):
            raise TypeError("Paths Must Be a String")
        if not paths:
            return []

        result = [
            path.strip()
            for path in paths.split("|")
            if path.strip()
        ]

        return result

    @staticmethod
    def split_single_path(paths):
        """Return the only path in raw path text, or an empty string if none.

        Surrounding whitespace is removed and empty segments are ignored.
        An empty string means no path was provided; required-path validation
        must reject it instead of passing it to filesystem APIs, where it can
        refer to the current directory.

        Args:
            paths: Raw path text. Must be a string, not a sequence of paths.

        Returns:
            str: The single path, or an empty string when no path is present.

        Raises:
            TypeError: If paths is not a string.
            ValueError: If more than one path is provided.
        """
        result = SanitizeFilePaths.split_multi_paths(paths)
        if len(result) > 1:
            raise ValueError(f"Multiple File Paths Were Provided: {paths!r}")
        return result[0] if result else ""
