def mediane(xs):
    """Return the median of a list of numbers.

    Parameters
    ----------
    xs : list
        List of numeric values.

    Returns
    -------
    float
        The median value. If the list length is odd, the middle element
        (after sorting) is returned. If the length is even, the average of
        the two middle elements is returned.

    Raises
    ------
    ValueError
        If the input list is empty.
    """
    if not xs:
        raise ValueError("Cannot compute median of an empty list")
    sorted_xs = sorted(xs)
    n = len(sorted_xs)
    mid = n // 2
    if n % 2 == 1:
        return sorted_xs[mid]
    else:
        return (sorted_xs[mid - 1] + sorted_xs[mid]) / 2


if __name__ == "__main__":
    import sys
    try:
        nombres = [float(arg) for arg in sys.argv[1:]]
        resultat = mediane(nombres)
        print(resultat)
    except ValueError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        sys.exit(1)
