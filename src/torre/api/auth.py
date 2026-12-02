from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from torre.api.deps import CurrentUserDep, UserServiceDep
from torre.schemas import Token, UserRead
from torre.security import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token", summary="Login: troca e-mail e senha por um token")
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: UserServiceDep,
) -> Token:
    # O padrão OAuth2 chama o campo de "username"; aqui ele recebe o e-mail.
    user = service.authenticate(form.username, form.password)
    return Token(access_token=create_access_token(str(user.id)))


@router.get("/me", summary="Mostra quem é o usuário dono do token")
def me(user: CurrentUserDep) -> UserRead:
    return UserRead.model_validate(user)
