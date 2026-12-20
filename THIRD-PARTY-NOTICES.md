# Third-party notices

ToolGate's own source is proposed under the MIT License (see `LICENSE`). It depends on and/or bundles third-party software:

| Component | Used in | License (direct dependency) |
|---|---|---|
| PyYAML | Python runtime dependency | MIT |
| React, React DOM | Dashboard (`web/src`, bundled in `web/dist`) | MIT |
| Vite, @vitejs/plugin-react-swc | Dashboard build tooling (not needed at runtime) | MIT |
| TypeScript | Dashboard types/build (dev dependency) | Apache-2.0 |
| @types/react, @types/react-dom | Dashboard type definitions (dev dependency) | MIT |

The bundled dashboard (`web/dist`) includes compiled React runtime code under its MIT license. Lockfile resolution (65 locked packages, checked against installed package metadata and the public npm registry): 34 MIT, 12 MPL-2.0 (all `lightningcss` platform packages — build-time CSS tooling, not bundled in the runtime dashboard), 11 Apache-2.0 AND MIT, 6 Apache-2.0, 1 ISC, 1 BSD-3-Clause. No GPL/AGPL/LGPL dependency. License texts for the bundled React/ReactDOM runtime, PyYAML and the MPL-2.0 build tool are included under `THIRD-PARTY-LICENSES/`; other build tooling license texts are available from their packages.

No third-party code was copied into ToolGate source except the declared dependencies; the demo/seed data and policies are synthetic.
