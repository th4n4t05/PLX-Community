from django.shortcuts import render


def forbidden(request, exception=None):
    return render(request, 'portal/error.html', {'authenticated': request.user.is_authenticated, 'csrf_error': False}, status=403)


def csrf_failure(request, reason=''):
    return render(request, 'portal/error.html', {'authenticated': False, 'csrf_error': True}, status=403)
