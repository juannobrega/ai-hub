"""Comandos administrativos.

ai-hub seed            cria workspace default, time e usuário admin
ai-hub create-api-key  emite uma chave de API
ai-hub check           verifica conectividade com as dependências
"""

import asyncio
import os
import secrets
from typing import Annotated

import typer
from sqlalchemy import select

from ai_hub.api.deps import DEFAULT_WORKSPACE_SLUG
from ai_hub.clients.redis import close_redis, ping_redis
from ai_hub.clients.weaviate import ping_weaviate
from ai_hub.config import get_settings
from ai_hub.db.models import (
    ApiKey,
    AuditLog,
    Credential,
    Membership,
    Provider,
    Team,
    User,
    Workspace,
)
from ai_hub.db.session import dispose_engine, get_sessionmaker
from ai_hub.logging import configure_logging
from ai_hub.security.api_keys import generate_api_key
from ai_hub.security.passwords import hash_password

app = typer.Typer(help="Administração do AI Hub", no_args_is_help=True)


@app.command()
def seed(
    email: Annotated[str, typer.Option(help="E-mail do administrador")] = "admin@ai-hub.local",
    password: Annotated[str | None, typer.Option(help="Senha; gerada se omitida")] = None,
) -> None:
    """Cria o workspace padrão, um time de plataforma e o usuário admin."""
    configure_logging()
    generated = password is None
    pwd = password or secrets.token_urlsafe(16)

    async def run() -> None:
        async with get_sessionmaker()() as session:
            ws = (
                await session.execute(
                    select(Workspace).where(Workspace.slug == DEFAULT_WORKSPACE_SLUG)
                )
            ).scalar_one_or_none()
            if ws is None:
                ws = Workspace(slug=DEFAULT_WORKSPACE_SLUG, name="Padrão", settings={})
                session.add(ws)
                await session.flush()
                typer.echo(f"  workspace criado: {ws.slug}")
            else:
                typer.echo(f"  workspace existente: {ws.slug}")

            team = (
                await session.execute(
                    select(Team).where(Team.workspace_id == ws.id, Team.slug == "plataforma")
                )
            ).scalar_one_or_none()
            if team is None:
                team = Team(
                    workspace_id=ws.id,
                    slug="plataforma",
                    name="Plataforma",
                    description="Time responsável pelo AI Hub",
                )
                session.add(team)
                await session.flush()
                typer.echo("  time criado: plataforma")

            user = (
                await session.execute(select(User).where(User.email == email.lower()))
            ).scalar_one_or_none()
            if user is None:
                user = User(
                    email=email.lower(),
                    display_name="Administrador",
                    password_hash=hash_password(pwd),
                    role="admin",
                )
                session.add(user)
                await session.flush()
                session.add(Membership(user_id=user.id, team_id=team.id, role="owner"))
                typer.echo(f"  usuário criado: {user.email}")
                if generated:
                    typer.secho(f"\n  senha gerada: {pwd}", fg=typer.colors.YELLOW, bold=True)
                    typer.echo("  (anote agora — não será exibida novamente)")
            else:
                typer.echo(f"  usuário existente: {user.email} (senha preservada)")

            # Provedores do dia 1 (ADR-0011): registrados já apontando para as
            # variáveis padrão do .env. Ficam habilitados, mas sem modelo
            # habilitado — o catálogo é sincronizado e revisado na UI.
            for slug, kind, cred_slug, cred_ref, nome in (
                ("anthropic", "anthropic", "anthropic-api-key", "ANTHROPIC_API_KEY", "Anthropic"),
                (
                    "openrouter",
                    "openrouter",
                    "openrouter-api-key",
                    "OPENROUTER_API_KEY",
                    "OpenRouter",
                ),
            ):
                existente = (
                    await session.execute(
                        select(Provider).where(
                            Provider.workspace_id == ws.id, Provider.slug == slug
                        )
                    )
                ).scalar_one_or_none()
                if existente is not None:
                    typer.echo(f"  provedor existente: {slug}")
                    continue

                credencial = (
                    await session.execute(
                        select(Credential).where(
                            Credential.workspace_id == ws.id,
                            Credential.slug == cred_slug,
                        )
                    )
                ).scalar_one_or_none()
                if credencial is None:
                    credencial = Credential(
                        workspace_id=ws.id,
                        slug=cred_slug,
                        name=f"{nome} (ambiente)",
                        kind="api_key",
                        backend="env",
                        ref=cred_ref,
                    )
                    session.add(credencial)
                    await session.flush()

                session.add(
                    Provider(
                        workspace_id=ws.id,
                        slug=slug,
                        kind=kind,
                        display_name=nome,
                        credential_id=credencial.id,
                        capabilities={
                            "chat": True,
                            "tools": True,
                            "vision": True,
                            "prompt_cache": kind == "anthropic",
                        },
                        enabled=True,
                    )
                )
                pendente = "" if os.environ.get(cred_ref) else "  (chave ainda não definida)"
                typer.echo(f"  provedor criado: {slug} → {cred_ref}{pendente}")

            await session.commit()
        await dispose_engine()

    typer.echo("Seed:")
    asyncio.run(run())
    typer.secho("✓ seed concluído", fg=typer.colors.GREEN)
    typer.echo(
        "\n  Próximo passo: preencha ANTHROPIC_API_KEY / OPENROUTER_API_KEY no .env,\n"
        "  então sincronize o catálogo em Configurações → Provedores."
    )


@app.command("create-api-key")
def create_api_key(
    name: Annotated[str, typer.Option(help="Nome identificador da chave")],
    email: Annotated[str | None, typer.Option(help="Associar a este usuário")] = None,
) -> None:
    """Emite uma chave de API. O valor é exibido uma única vez."""
    configure_logging()

    async def run() -> None:
        async with get_sessionmaker()() as session:
            ws = (
                await session.execute(
                    select(Workspace).where(Workspace.slug == DEFAULT_WORKSPACE_SLUG)
                )
            ).scalar_one_or_none()
            if ws is None:
                typer.secho("Rode 'ai-hub seed' primeiro.", fg=typer.colors.RED)
                raise typer.Exit(1)

            user_id = None
            if email:
                user = (
                    await session.execute(select(User).where(User.email == email.lower()))
                ).scalar_one_or_none()
                if user is None:
                    typer.secho(f"Usuário '{email}' não encontrado.", fg=typer.colors.RED)
                    raise typer.Exit(1)
                user_id = user.id

            env = "live" if get_settings().is_production else "test"
            gen = generate_api_key(env)
            session.add(
                ApiKey(
                    workspace_id=ws.id,
                    user_id=user_id,
                    name=name,
                    prefix=gen.prefix,
                    key_hash=gen.key_hash,
                    scopes=[],
                )
            )
            await session.commit()
            typer.secho(f"\n  {gen.full_key}\n", fg=typer.colors.YELLOW, bold=True)
            typer.echo("  Guarde agora: o valor não é recuperável.")
        await dispose_engine()

    asyncio.run(run())


@app.command("set-password")
def set_password(
    email: Annotated[str, typer.Option(help="E-mail do usuário")],
    password: Annotated[str | None, typer.Option(help="Senha; gerada se omitida")] = None,
) -> None:
    """Define a senha de um usuário. Serve como recuperação de acesso."""
    configure_logging()
    generated = password is None
    pwd = password or secrets.token_urlsafe(16)

    async def run() -> None:
        async with get_sessionmaker()() as session:
            user = (
                await session.execute(select(User).where(User.email == email.strip().lower()))
            ).scalar_one_or_none()
            if user is None:
                typer.secho(f"Usuário '{email}' não encontrado.", fg=typer.colors.RED)
                raise typer.Exit(1)
            user.password_hash = hash_password(pwd)
            session.add(
                AuditLog(
                    workspace_id=user.id,  # sem workspace no contexto do CLI
                    actor_kind="system",
                    action="user.password_reset",
                    resource_kind="user",
                    resource_id=user.id,
                )
            )
            await session.commit()
            typer.secho(f"✓ senha definida para {user.email}", fg=typer.colors.GREEN)
            if generated:
                typer.secho(f"\n  {pwd}\n", fg=typer.colors.YELLOW, bold=True)
                typer.echo("  Anote agora — não será exibida novamente.")
        await dispose_engine()

    asyncio.run(run())


@app.command()
def check() -> None:
    """Verifica conectividade com Postgres, Redis e Weaviate."""
    configure_logging()

    async def run() -> int:
        from sqlalchemy import text

        failures = 0
        try:
            async with get_sessionmaker()() as session:
                await session.execute(text("select 1"))
            typer.secho("  postgres  ok", fg=typer.colors.GREEN)
        except Exception as exc:  # noqa: BLE001 - comando de diagnóstico reporta tudo
            typer.secho(f"  postgres  falhou: {str(exc)[:120]}", fg=typer.colors.RED)
            failures += 1

        for label, probe in (("redis", ping_redis), ("weaviate", ping_weaviate)):
            ok, err = await probe()
            if ok:
                typer.secho(f"  {label:9s} ok", fg=typer.colors.GREEN)
            else:
                typer.secho(f"  {label:9s} falhou: {err}", fg=typer.colors.RED)
                failures += 1

        await close_redis()
        await dispose_engine()
        return failures

    if asyncio.run(run()):
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
