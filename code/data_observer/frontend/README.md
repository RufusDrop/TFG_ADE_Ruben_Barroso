# Frontend del visualizador

Este frontend está desarrollado con React, Vite y Tailwind CSS. Su función es mostrar el mapa interactivo, las capas coropléticas, los anuncios de Airbnb y los paneles de consulta territorial.

## Instalación

Desde la raíz del proyecto:

```powershell
Set-Location .\code\data_observer\frontend
npm.cmd install
```

## Arranque en desarrollo

```powershell
Set-Location .\code\data_observer\frontend
npm.cmd run dev
```

La dirección habitual es:

- `http://localhost:5173`

## Compilación para producción

```powershell
Set-Location .\code\data_observer\frontend
npm.cmd run build
```

## Variable de entorno opcional

Si el backend no está en la URL por defecto, se puede crear el archivo `frontend/.env` con este contenido:

```env
VITE_API_BASE_URL=http://localhost:8000
```

## Dependencia del backend

El frontend necesita que el backend esté ya levantado y accesible. Por defecto espera encontrarlo en:

- `http://localhost:8000`
