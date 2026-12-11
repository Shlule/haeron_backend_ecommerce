import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from .test_backoffice import run

TEMPLATES = "query { engravingTemplates { name location } }"


@pytest.mark.django_db
def test_a_customer_cannot_read_where_the_hidden_codes_are():
    user = get_user_model().objects.create_user(username="client", email="client@test.com", password="x")
    user.groups.add(Group.objects.create(name="customer"))
    assert run(TEMPLATES, user).errors
    user.groups.add(Group.objects.create(name="production_manager"))
    user = get_user_model().objects.get(pk=user.pk)  # roles are read once per request user
    assert not run(TEMPLATES, user).errors
