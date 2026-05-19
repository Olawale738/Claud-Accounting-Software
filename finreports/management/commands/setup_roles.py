"""Create default roles and users for Aetheryon."""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group

class Command(BaseCommand):
    help = 'Create Admin, Manager, Worker groups and default users'

    def handle(self, *args, **options):
        for name in ['Admin', 'Manager', 'Worker']:
            Group.objects.get_or_create(name=name)
            self.stdout.write(f'  Group: {name} ✓')

        defaults = [
            ('admin',   'Admin@Ocean1', 'Admin',   True),
            ('manager', 'Manager@Ocean1', 'Manager', False),
            ('worker',  'Worker@Ocean1',  'Worker',  False),
        ]
        for uname, pw, role, is_super in defaults:
            user, created = User.objects.get_or_create(username=uname)
            if created:
                user.set_password(pw)
                user.is_superuser = is_super
                user.is_staff = is_super
                user.save()
            grp = Group.objects.get(name=role)
            user.groups.add(grp)
            status = 'Created' if created else 'Exists'
            self.stdout.write(f'  User: {uname} ({role}) — {status}')

        self.stdout.write(self.style.SUCCESS('\n✓ All roles and users are ready.'))
