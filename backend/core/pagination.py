"""Pagination for the user list."""

from batches.pagination import StandardResultsSetPagination


class UserPagination(StandardResultsSetPagination):
    page_size = 500        # the Users screens show everyone; a newly added employee must not land on a hidden page
    max_page_size = 500
