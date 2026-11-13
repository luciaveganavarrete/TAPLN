param(
    [switch]$SinExtraer,
    [string]$Titulo = ""
)

$ErrorActionPreference = "Stop"

function Ejecutar-Paso {
    param([string]$Mensaje, [scriptblock]$Comando)
    Write-Host "`n========================================" -ForegroundColor Cyan
    Write-Host " $Mensaje" -ForegroundColor Cyan
    Write-Host "========================================" -ForegroundColor Cyan
    & $Comando
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Error ejecutando: $Mensaje (Código de salida: $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
}

if (-not $SinExtraer) {
    Ejecutar-Paso "Paso 1: Extrayendo texto crudo de los PDFs..." {
        uv run python -m ingesta.extraer
    }
} else {
    Write-Host "`n[Saltando Paso 1: Extracción de PDFs]" -ForegroundColor Yellow
}

Ejecutar-Paso "Paso 2: Limpiando y segmentando..." {
    if ($Titulo -ne "") {
        uv run python -m ingesta.procesar --config src/config/ingesta.toml --titulo $Titulo
    } else {
        uv run python -m ingesta.procesar --config src/config/ingesta.toml
    }
}

Ejecutar-Paso "Paso 3: Troceando en chunks..." {
    if ($Titulo -ne "") {
        uv run python -m chunking.trocear --config src/config/chunking.toml --titulo $Titulo
    } else {
        uv run python -m chunking.trocear --config src/config/chunking.toml
    }
}

Ejecutar-Paso "Paso 4.1: Generando índice BM25..." {
    uv run python src/embeddings/embeber_bm25.py --config src/config/embeddings.toml
}

Ejecutar-Paso "Paso 4.2: Generando embeddings densos..." {
    uv run python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
}

Write-Host "`n========================================" -ForegroundColor Green
Write-Host " ¡Pipeline completado con éxito!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
