from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.auth import service
from app.auth.models import User
from app.core.database import SessionDep

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_current_user(session: SessionDep, token: Annotated[str, Depends(oauth2_scheme)]) -> User:
    credentials_error = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        user_id = service.user_id_from_access_token(token)
    except jwt.InvalidTokenError:
        raise credentials_error from None
    user = session.get(User, user_id)
    if user is None:
        raise credentials_error
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
