import secrets
from contextlib import asynccontextmanager
from dataclasses import asdict
from os import getenv
from pathlib import Path
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi import Path as PathParameter
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.application.catalog import CatalogService, parse_game
from app.application.services import SESSION_SECONDS, AccountService, RecommendationService
from app.domain.models import CRITERIA, GENRES, Game
from app.infrastructure.database import Database
from app.settings import ROOT, database_path
from app.web_forms import decimal, parse_filters, parse_profile, profile_values, visible

COOKIE = "game_pick_session"
GameId = Annotated[int, PathParameter(ge=1, le=2_147_483_647)]
templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
templates.env.filters.update(decimal=decimal, visible=visible)
templates.env.globals["cover_ids"] = {
    int(image.stem) for image in (ROOT / "app" / "static" / "covers").glob("*.webp")
    if image.stem.isascii() and image.stem.isdecimal()
}


async def posted_form(request: Request) -> FormData:
    # Формы используют обычные текстовые поля, загрузка файлов не требуется.
    content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if content_type != "application/x-www-form-urlencoded":
        raise HTTPException(403, "Требуется отправить форму с кодом защиты.")
    size_limit = 32_768
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > size_limit:
            raise HTTPException(413, "Слишком большой объём данных формы.")
        body.extend(chunk)
    try:
        fields = parse_qsl(body.decode("utf-8"), keep_blank_values=True, max_num_fields=50)
    except ValueError:
        raise HTTPException(422, "Не удалось прочитать данные формы.") from None
    return FormData(fields)


def create_app(path: Path | None = None) -> FastAPI:
    database = Database(path if path is not None else database_path())
    accounts = AccountService(database)
    catalog = CatalogService(database)
    recommendations = RecommendationService(database)

    @asynccontextmanager
    async def lifespan(_app):
        database.initialize()
        yield

    app = FastAPI(title="Во что сыграть?", version="1.0", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")

    def get_session(request):
        if not hasattr(request.state, "game_session"):
            request.state.game_session = accounts.session(request.cookies.get(COOKIE))
        return request.state.game_session

    def current_user(request):
        session = get_session(request)
        return accounts.user(session.user_id) if session and session.user_id is not None else None

    def require_admin(request):
        user = current_user(request)
        if not user or not user.is_admin:
            raise HTTPException(403, "Эта страница доступна администратору.")
        return user

    def check_csrf(request, form):
        session = get_session(request)
        received = str(form.get("csrf", "")).encode()
        if not session or not secrets.compare_digest(session.csrf.encode(), received):
            raise HTTPException(403, "Код защиты формы истёк. Обновите страницу.")
        return session

    def set_cookie(response, request, session):
        secure = request.url.scheme == "https" or getenv("GAME_PICK_SECURE_COOKIE") == "1"
        response.set_cookie(COOKIE, session.token, max_age=SESSION_SECONDS, httponly=True,
                            samesite="lax", secure=secure)
        return response

    def show(request, template, *, status=200, **context):
        session = get_session(request)
        return templates.TemplateResponse(
            request=request, name=template, status_code=status,
            context={
                "user": current_user(request), "csrf": session.csrf if session else "",
                "genres": GENRES, "criteria": CRITERIA, **context,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def show_error(request, error):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": error.detail}, status_code=error.status_code)
        return show(request, "error.html", status=error.status_code, error=error.detail)

    @app.exception_handler(RequestValidationError)
    async def invalid_parameters(request, _error):
        return await show_error(request, HTTPException(422, "Проверьте параметры страницы."))

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        games = catalog.list_games()
        by_id = {game.id: game for game in games}
        featured = [by_id[game_id] for game_id in (1145360, 413150, 367520, 548430) if game_id in by_id]
        return show(request, "home.html", page="home", count=len(games),
                    featured=featured or games[:4], portal=by_id.get(620))

    def auth_page(request, mode, *, message="", email="", status=200):
        session = get_session(request)
        if session is None:
            session = accounts.new_session()
            request.state.game_session = session
            response = show(request, "auth.html", status=status, mode=mode, message=message, email=email)
            return set_cookie(response, request, session)
        return show(request, "auth.html", status=status, mode=mode, message=message, email=email)

    @app.get("/register", response_class=HTMLResponse)
    def registration_form(request: Request):
        if current_user(request):
            return RedirectResponse("/profile", 303)
        return auth_page(request, "register")

    @app.post("/register", response_class=HTMLResponse)
    def register(request: Request, form: FormData = Depends(posted_form)):
        session = check_csrf(request, form)
        email = str(form.get("email", ""))
        password = str(form.get("password", ""))
        try:
            user = accounts.register(email, password)
        except ValueError as error:
            return auth_page(request, "register", message=str(error), email=email, status=422)
        new_session = accounts.new_session(user.id, previous=session.token)
        return set_cookie(RedirectResponse("/profile", 303), request, new_session)

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request):
        if current_user(request):
            return RedirectResponse("/profile", 303)
        return auth_page(request, "login")

    @app.post("/login", response_class=HTMLResponse)
    def login(request: Request, form: FormData = Depends(posted_form)):
        session = check_csrf(request, form)
        email = str(form.get("email", ""))
        user = accounts.authenticate(email, str(form.get("password", "")))
        if not user:
            return auth_page(request, "login", message="Адрес или пароль не совпадает.", email=email, status=422)
        new_session = accounts.new_session(user.id, previous=session.token)
        return set_cookie(RedirectResponse("/profile", 303), request, new_session)

    @app.post("/logout")
    def logout(request: Request, form: FormData = Depends(posted_form)):
        session = check_csrf(request, form)
        accounts.revoke_session(session.token)
        response = RedirectResponse("/", 303)
        response.delete_cookie(COOKIE)
        return response

    @app.get("/profile", response_class=HTMLResponse)
    def profile(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", 303)
        return show(request, "profile.html", page="profile", values=profile_values(accounts.preferences(user.id)))

    @app.post("/profile", response_class=HTMLResponse)
    def save_profile(request: Request, form: FormData = Depends(posted_form)):
        check_csrf(request, form)
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", 303)
        try:
            preferences = parse_profile(form)
            accounts.save_preferences(user.id, preferences)
        except ValueError as error:
            values = dict(form) | {"genres": form.getlist("genres")}
            return show(request, "profile.html", status=422, page="profile", values=values, message=str(error))
        return RedirectResponse("/recommendations", 303)

    @app.get("/recommendations", response_class=HTMLResponse)
    def ranking(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", 303)
        sort_order = request.query_params.get("sort", "score")
        try:
            filters = parse_filters(request.query_params)
            if sort_order not in {"score", "price", "reviews"}:
                raise ValueError("Выберите способ сортировки из списка.")
        except ValueError as error:
            return show(request, "ranking.html", status=422, page="ranking", message=str(error),
                        rows=[], filters=request.query_params, sort_order="score")
        result = recommendations.build_recommendations(user.id, **filters)
        rows = list(enumerate(result.ranking, start=1))
        if sort_order == "price":
            rows.sort(key=lambda row: row[1].game.price)
        if sort_order == "reviews":
            rows.sort(key=lambda row: row[1].game.review_percent, reverse=True)
        return show(request, "ranking.html", page="ranking", rows=rows, filters=filters, sort_order=sort_order,
                    preferences=result.preferences, active_weights=result.preferences.effective_weights())

    @app.get("/games", response_class=HTMLResponse)
    def games_page(request: Request):
        return show(request, "catalog.html", page="catalog", games=catalog.list_games())

    def require_game(game_id):
        selected = catalog.game(game_id)
        if selected is None:
            raise HTTPException(404, "Игра не найдена.")
        return selected

    @app.get("/games/{game_id}", response_class=HTMLResponse)
    def game_details(request: Request, game_id: GameId):
        return show(request, "game.html", page="catalog", game=require_game(game_id))

    @app.get("/compare", response_class=HTMLResponse)
    def compare(request: Request):
        ids = request.query_params.getlist("ids")
        try:
            if len(ids) > 4:
                raise ValueError
            game_ids = list(dict.fromkeys(map(int, ids)))
            if not 2 <= len(game_ids) <= 4 or len(game_ids) != len(ids):
                raise ValueError
            if any(not 1 <= game_id <= 2_147_483_647 for game_id in game_ids):
                raise ValueError
        except ValueError:
            raise HTTPException(422, "Для сравнения выберите от двух до четырёх разных игр.") from None
        from_ranking = request.query_params.get("source") == "ranking" and current_user(request) is not None
        back_url = "/recommendations" if from_ranking else "/games"
        ranking_query = request.query_params.get("ranking_query")
        if from_ranking and ranking_query:
            back_url += f"?{ranking_query}"
        return show(request, "compare.html", page="catalog",
                    games=[require_game(game_id) for game_id in game_ids],
                    back_url=back_url, from_ranking=from_ranking)

    @app.get("/api/games", response_model=list[Game])
    def api_games():
        return catalog.list_games()

    @app.get("/api/games/{game_id}", response_model=Game)
    def api_game(game_id: GameId):
        return require_game(game_id)

    @app.get("/admin/games", response_class=HTMLResponse)
    def admin_list(request: Request):
        require_admin(request)
        return show(request, "admin.html", page="admin", games=catalog.list_games())

    def edit_page(request, game_id=None, values=None, message="", status=200):
        if values is None:
            values = {}
            if game_id is not None:
                game = require_game(game_id)
                values = asdict(game) | {"genres": "|".join(game.genres)}
        return show(request, "edit_game.html", status=status, page="admin",
                    game_id=game_id, values=values, message=message)

    @app.get("/admin/games/new", response_class=HTMLResponse)
    def new_game(request: Request):
        require_admin(request)
        return edit_page(request)

    @app.get("/admin/games/{game_id}/edit", response_class=HTMLResponse)
    def edit_game(request: Request, game_id: GameId):
        require_admin(request)
        return edit_page(request, game_id)

    def store_game(request, form, game_id=None):
        require_admin(request)
        check_csrf(request, form)
        values = dict(form)
        if game_id is not None:
            values["id"] = game_id
        try:
            game = parse_game(values)
            catalog.save(game, editing=game_id is not None)
        except ValueError as error:
            return edit_page(request, game_id, values, str(error), status=422)
        except LookupError as error:
            raise HTTPException(404, str(error)) from None
        return RedirectResponse("/admin/games", 303)

    @app.post("/admin/games/new", response_class=HTMLResponse)
    def add_game(request: Request, form: FormData = Depends(posted_form)):
        return store_game(request, form)

    @app.post("/admin/games/{game_id}/edit", response_class=HTMLResponse)
    def update_game(request: Request, game_id: GameId, form: FormData = Depends(posted_form)):
        return store_game(request, form, game_id)

    @app.post("/admin/games/{game_id}/delete")
    def delete_game(request: Request, game_id: GameId, form: FormData = Depends(posted_form)):
        require_admin(request)
        check_csrf(request, form)
        if not catalog.delete(game_id):
            raise HTTPException(404, "Игра не найдена.")
        return RedirectResponse("/admin/games", 303)

    return app


app = create_app()
