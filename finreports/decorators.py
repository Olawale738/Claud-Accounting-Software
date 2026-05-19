from functools import wraps
from django.shortcuts import redirect

ROLE_ADMIN   = 'Admin'
ROLE_MANAGER = 'Manager'
ROLE_WORKER  = 'Worker'

PAGE_ROLES = {
    'index':          ['all'],
    'dashboard':      ['all'],
    'bs':             [ROLE_ADMIN, ROLE_MANAGER],
    'pl':             [ROLE_ADMIN, ROLE_MANAGER],
    'cashflow':       [ROLE_ADMIN, ROLE_MANAGER],
    'trialbalance':   [ROLE_ADMIN, ROLE_MANAGER],
    'generalledger':  [ROLE_ADMIN, ROLE_MANAGER],
    'notes':          [ROLE_ADMIN, ROLE_MANAGER],
    'budget':         [ROLE_ADMIN, ROLE_MANAGER],
    'araging':        ['all'],
    'apaging':        ['all'],
    'fixedassets':    [ROLE_ADMIN, ROLE_MANAGER],
    'payroll':        ['all'],
}

def get_user_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return ROLE_ADMIN
    groups = list(user.groups.values_list('name', flat=True))
    for role in [ROLE_ADMIN, ROLE_MANAGER, ROLE_WORKER]:
        if role in groups:
            return role
    return None

def user_can_access(user, page_name):
    if not user.is_authenticated:
        return False
    role = get_user_role(user)
    allowed = PAGE_ROLES.get(page_name, [ROLE_ADMIN])
    return 'all' in allowed or role in allowed

def login_required_role(page_name):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f'/finreports/login/?next={request.path}')
            if not user_can_access(request.user, page_name):
                return redirect('/finreports/access-denied/')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator

def require_roles(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f'/finreports/login/?next={request.path}')
            role = get_user_role(request.user)
            if role not in roles:
                return redirect('/finreports/access-denied/')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
