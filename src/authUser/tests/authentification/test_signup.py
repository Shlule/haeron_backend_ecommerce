import pytest
from django.contrib.auth import get_user_model
from allauth.account.models import EmailAddress

User = get_user_model()


@pytest.mark.django_db
def test_signup(graphql_client):
    mutation = """
mutation {
    signup(
        input:{
            userName:"bob"
            email:"bob@test.com"
            password:"Password123!"
            emailConfirmation:"bob@test.com"
            passwordConfirmation:"Password123!"
            phone:"0600000000"
        }
    )
}


    """
    result = graphql_client.query(mutation)

    assert result.errors is None
    assert User.objects.filter(username="bob").exists()
    assert EmailAddress.objects.filter(email="bob@test.com", verified=False).exists()


SIGNUP = """mutation($u: String!, $e: String!, $p: String) { signup(input: {userName: $u, email: $e, emailConfirmation: $e,
    password: "Password123!", passwordConfirmation: "Password123!", phone: $p}) }"""


@pytest.mark.django_db
def test_signup_keeps_the_phone(graphql_client):
    graphql_client.query(SIGNUP, variables={"u": "carl", "e": "carl@test.com", "p": "06 00 00 00 00"})
    assert User.objects.get(username="carl").phone == "06 00 00 00 00"
    graphql_client.query(SIGNUP, variables={"u": "dana", "e": "dana@test.com", "p": None})
    assert User.objects.get(username="dana").phone == ""


@pytest.mark.django_db
def test_signup_refuses_a_taken_username_or_a_bad_phone(graphql_client):
    graphql_client.query(SIGNUP, variables={"u": "carl", "e": "carl@test.com", "p": ""})
    taken = graphql_client.query(SIGNUP, variables={"u": "Carl", "e": "other@test.com", "p": ""}, assert_no_errors=False)
    assert "Username already in use" in taken.errors[0]["message"]
    bad = graphql_client.query(SIGNUP, variables={"u": "erin", "e": "erin@test.com", "p": "abc"}, assert_no_errors=False)
    assert "valid phone" in bad.errors[0]["message"]
    assert not User.objects.filter(username="erin").exists()
