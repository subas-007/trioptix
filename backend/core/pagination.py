from rest_framework.pagination import LimitOffsetPagination


class DefaultPagination(LimitOffsetPagination):
    """Spec §9.1: ?limit= (default 50, max 500), ?offset=."""

    default_limit = 50
    max_limit = 500
