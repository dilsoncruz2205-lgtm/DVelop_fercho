/* ============================================================================
   Tabla de staging de ejemplo para la carga mensual.

   Ajusta el nombre de la base, el nombre de la tabla y las columnas para que
   coincidan EXACTAMENTE con el orden y la cantidad de campos de tu archivo
   (delimitado por "~").

   Recomendación: usar una tabla de "staging" con todas las columnas de tipo
   texto (NVARCHAR). Así la carga nunca falla por conversiones de tipo, y luego
   transformas/validas los datos hacia tu tabla final con un procedimiento.
   ============================================================================ */

USE [MiBaseDeDatos];
GO

IF OBJECT_ID('dbo.MiTablaStaging', 'U') IS NOT NULL
    DROP TABLE dbo.MiTablaStaging;
GO

CREATE TABLE dbo.MiTablaStaging
(
    Columna1   NVARCHAR(255)  NULL,
    Columna2   NVARCHAR(255)  NULL,
    Columna3   NVARCHAR(255)  NULL,
    Columna4   NVARCHAR(255)  NULL,
    Columna5   NVARCHAR(255)  NULL
    -- ... agrega tantas columnas como tenga tu archivo, en el mismo orden.
);
GO

/* ----------------------------------------------------------------------------
   Permisos para autenticación de Windows.
   Reemplaza DOMINIO\Usuario por la cuenta de Windows que ejecutará la tarea
   programada (o la cuenta del servicio de SQL Server si usas BULK INSERT).
   ---------------------------------------------------------------------------- */

-- CREATE LOGIN [DOMINIO\Usuario] FROM WINDOWS;
-- CREATE USER  [DOMINIO\Usuario] FOR LOGIN [DOMINIO\Usuario];
-- ALTER ROLE db_datawriter ADD MEMBER [DOMINIO\Usuario];
-- ALTER ROLE db_datareader ADD MEMBER [DOMINIO\Usuario];

/* Para BULK INSERT el login además necesita el permiso a nivel de servidor:
   GRANT ADMINISTER BULK OPERATIONS TO [DOMINIO\Usuario];
   (o pertenecer al rol de servidor 'bulkadmin').                              */
GO
