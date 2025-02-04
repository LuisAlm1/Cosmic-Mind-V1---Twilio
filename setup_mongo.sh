#!/bin/bash

# Carga variables de entorno del archivo .env
source .env

# Comandos de MongoDB para crear base de datos y usuario
mongo <<EOF
use admin
db.createUser({
  user: "$MONGO_INITDB_ROOT_USERNAME",
  pwd: "$MONGO_INITDB_ROOT_PASSWORD",
  roles: [{ role: "userAdminAnyDatabase", db: "admin" }]
})

use $MONGO_DB
db.createUser({
  user: "$MONGO_USER",
  pwd: "$MONGO_PASSWORD",
  roles: [{ role: "readWrite", db: "$MONGO_DB" }]
})
EOF

echo "Base de datos y usuario creados correctamente."
