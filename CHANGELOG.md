# CHANGELOG

<!-- version list -->

## v0.8.0 (2026-12-03)

### Bug Fixes

- Reloading the integration no longer fails setup
  ([#14](https://github.com/RomRider/jinjaboard/pull/14),
  [`7cd676f`](https://github.com/RomRider/jinjaboard/commit/7cd676f42478a6e8a567ded43116bee40fde41e7))

- **security**: Reject results that YAML aliases blow up
  ([#12](https://github.com/RomRider/jinjaboard/pull/12),
  [`31094eb`](https://github.com/RomRider/jinjaboard/commit/31094eb09f4fb3abc84ef329d3f281661d38ee4b))

### Chores

- Drop the never-sent render_timeout error code
  ([#17](https://github.com/RomRider/jinjaboard/pull/17),
  [`41709b0`](https://github.com/RomRider/jinjaboard/commit/41709b021deeb2ddc2b15cde30f12775f32b4509))

### Documentation

- Fix strategy example for the UI raw configuration editor
  ([`e73446a`](https://github.com/RomRider/jinjaboard/commit/e73446ad7f57dd656fa395cf5866d3c10f7fedf2))

### Features

- **security**: Require every included file to be authorized
  ([#13](https://github.com/RomRider/jinjaboard/pull/13),
  [`027e550`](https://github.com/RomRider/jinjaboard/commit/027e550035332b6f9a90e319c46db87f197c4621))

### Performance Improvements

- Compile templates off the event loop ([#15](https://github.com/RomRider/jinjaboard/pull/15),
  [`a8238bf`](https://github.com/RomRider/jinjaboard/commit/a8238bf130ec9a143cc82a2a8be47590fcd4e52d))

### Refactoring

- Pass render-wide values as one RenderContext
  ([#16](https://github.com/RomRider/jinjaboard/pull/16),
  [`2f286fe`](https://github.com/RomRider/jinjaboard/commit/2f286feff9ea4f390a0fdeecc55fd52c5ceea64c))

### Testing

- **devcontainer**: Add include allowlist and secrets views to errors dashboard
  ([#13](https://github.com/RomRider/jinjaboard/pull/13),
  [`027e550`](https://github.com/RomRider/jinjaboard/commit/027e550035332b6f9a90e319c46db87f197c4621))

- **devcontainer**: Include a file outside every authorized folder
  ([#13](https://github.com/RomRider/jinjaboard/pull/13),
  [`027e550`](https://github.com/RomRider/jinjaboard/commit/027e550035332b6f9a90e319c46db87f197c4621))


## v0.7.2 (2026-11-29)

### Bug Fixes

- Report source line numbers for YAML and include errors
  ([#8](https://github.com/RomRider/jinjaboard/pull/8),
  [`341b7f7`](https://github.com/RomRider/jinjaboard/commit/341b7f7f1e6e159780f01aa1f36502b654617a3f))

- Satisfy mypy for untrusted include tag constructors
  ([#9](https://github.com/RomRider/jinjaboard/pull/9),
  [`e40d8ae`](https://github.com/RomRider/jinjaboard/commit/e40d8ae02c3b9ddea175739c602ea455428c6258))

- **security**: Render only admin-saved strategies and literal include tags
  ([#9](https://github.com/RomRider/jinjaboard/pull/9),
  [`e40d8ae`](https://github.com/RomRider/jinjaboard/commit/e40d8ae02c3b9ddea175739c602ea455428c6258))

### Chores

- Add TOC to README
  ([`c3667b6`](https://github.com/RomRider/jinjaboard/commit/c3667b6caf2a05c5d947f6c09661e36ef471079e))

- Fix README indentation
  ([`5cfce88`](https://github.com/RomRider/jinjaboard/commit/5cfce88d2b8a9c4646e2ece1784ef3c7d61ac38f))

### Continuous Integration

- Replace custom release scripts with python-semantic-release
  ([`6cd5410`](https://github.com/RomRider/jinjaboard/commit/6cd5410c5b51a555b3c6b6fecf0cb3b0bb37559a))

- Run tests once per commit ([#10](https://github.com/RomRider/jinjaboard/pull/10),
  [`3e07278`](https://github.com/RomRider/jinjaboard/commit/3e072788893554e4319ae56b46669932f96cf87b))

### Documentation

- Shorten README for users ([#9](https://github.com/RomRider/jinjaboard/pull/9),
  [`e40d8ae`](https://github.com/RomRider/jinjaboard/commit/e40d8ae02c3b9ddea175739c602ea455428c6258))


## v0.7.1 (2026-07-30)

### Bug Fixes

- Add symlink handling in path guard
  ([`30e7a80`](https://github.com/RomRider/jinjaboard/commit/30e7a8038a3e783dee1e4c4da5a56d55315f7e1f))

### Chores

- Devcontainer uses symlinks instead of bind mounts
  ([`ac65963`](https://github.com/RomRider/jinjaboard/commit/ac6596365585ae08f47be34c1f72d39e7d8024cb))

- Fix test dashboard
  ([`3ab7bc7`](https://github.com/RomRider/jinjaboard/commit/3ab7bc7b6182e6690eb339235ba7499002b51a6d))


## v0.7.0 (2026-07-30)

### Bug Fixes

- Reorder commit and tag steps in release workflow
  ([`037d429`](https://github.com/RomRider/jinjaboard/commit/037d4295cb34ca027054086b9be0a18d4b5a5128))

### Features

- Auto-indent macros
  ([`f2594b2`](https://github.com/RomRider/jinjaboard/commit/f2594b2f24881be6d76f2c971882fb23c9ffe04c))


## v0.6.1 (2026-07-29)

### Bug Fixes

- Don't let NODE_ENV=production suppress devDependency install in release build
  ([#7](https://github.com/RomRider/jinjaboard/pull/7),
  [`3806036`](https://github.com/RomRider/jinjaboard/commit/380603624b84905bf46efa5bb44822baddc07c7a))


## v0.6.0 (2026-07-29)

### Bug Fixes

- Ensure NODE_ENV is set to production for frontend build
  ([`2764ef0`](https://github.com/RomRider/jinjaboard/commit/2764ef0e3bfe85aacf5aaf45ae9dc2ae1607d6eb))

### Chores

- Add ESLint and TypeScript support, refactor strategy components
  ([#6](https://github.com/RomRider/jinjaboard/pull/6),
  [`018325f`](https://github.com/RomRider/jinjaboard/commit/018325f8076de72d41ec163c9cab618186c9773c))

- Update README
  ([`38cfd84`](https://github.com/RomRider/jinjaboard/commit/38cfd840d3cf2057300aba2a177fb2059580c6c2))

### Features

- Add a debug feature ([#5](https://github.com/RomRider/jinjaboard/pull/5),
  [`ea1d094`](https://github.com/RomRider/jinjaboard/commit/ea1d094aebff26fa49031a105131c921fdc5629e))

- Add debug: option for inspecting rendered templates in the console
  ([#5](https://github.com/RomRider/jinjaboard/pull/5),
  [`ea1d094`](https://github.com/RomRider/jinjaboard/commit/ea1d094aebff26fa49031a105131c921fdc5629e))


## v0.5.0 (2026-07-28)

### Chores

- Add real tests ([#4](https://github.com/RomRider/jinjaboard/pull/4),
  [`a509cce`](https://github.com/RomRider/jinjaboard/commit/a509cce9aa4b79f175b620fcf2f660c80beaf37d))

### Features

- Add jjb.user and jjb.client template context variables with user and browser info
  ([#4](https://github.com/RomRider/jinjaboard/pull/4),
  [`a509cce`](https://github.com/RomRider/jinjaboard/commit/a509cce9aa4b79f175b620fcf2f660c80beaf37d))

- Introduce globals as file support in JinjaBoard
  ([`30e79ff`](https://github.com/RomRider/jinjaboard/commit/30e79ff2af47529b5911680c12c5d634e437b69d))

- Introduce jjb.user and jjb.client context variables for enhanced template rendering
  ([#4](https://github.com/RomRider/jinjaboard/pull/4),
  [`a509cce`](https://github.com/RomRider/jinjaboard/commit/a509cce9aa4b79f175b620fcf2f660c80beaf37d))

- Support for jinja in global variables
  ([`2a7083a`](https://github.com/RomRider/jinjaboard/commit/2a7083a4a0bf9ae31a16ec65d8dc20a370135116))


## v0.4.0 (2026-07-22)

### Chores

- Get rid of .j2 reference in the README and add a note about yaml.j2 files.
  ([`b5d4eaf`](https://github.com/RomRider/jinjaboard/commit/b5d4eaf9f1f8aec553cdc42b67ef9a4697cd4b62))

- Remove unimplemented features from README
  ([`5fc300a`](https://github.com/RomRider/jinjaboard/commit/5fc300ab7caf50da73a9acf993f3fdd747248c75))

- Update commands for starting and stopping Home Assistant in devcontainer tasks
  ([`d8868cb`](https://github.com/RomRider/jinjaboard/commit/d8868cb1482bee8274f27eaa65f0a885430ca533))

### Documentation

- Add note on Home Assistant template output size limit in README
  ([`d6110ab`](https://github.com/RomRider/jinjaboard/commit/d6110ab06c32af5131a02a0af97ec21d1563aed3))

- Add usage tip for managing dashboards as files in README
  ([`6647aaa`](https://github.com/RomRider/jinjaboard/commit/6647aaa2c0dff6c896bea178003b5a262c94b2dd))

- Enhance README with real-world examples and clarify dashboard functionality
  ([`f7c53ff`](https://github.com/RomRider/jinjaboard/commit/f7c53ff3d6d17bf147cde1345777326e3d21fd80))

### Features

- Enhance error handling and reporting for JinjaBoard templates
  ([`fe369eb`](https://github.com/RomRider/jinjaboard/commit/fe369eb4ac27dc8df80ea3afc85a5f4dfd6ae63c))

- Implement macro support for JinjaBoard templates
  ([`b0fe816`](https://github.com/RomRider/jinjaboard/commit/b0fe8167d30a5fed61af01aab9074124a2bf8e8f))

- Improve error message formatting for YAML parse errors
  ([`fe369eb`](https://github.com/RomRider/jinjaboard/commit/fe369eb4ac27dc8df80ea3afc85a5f4dfd6ae63c))

- Improve security, requires allowing files or folders to be used by jinjaboard as templates
  ([#2](https://github.com/RomRider/jinjaboard/pull/2),
  [`fc96728`](https://github.com/RomRider/jinjaboard/commit/fc9672890516e658366f84d177cecd3f881cbfe3))


## v0.3.0 (2026-07-21)

### Chores

- Add migration guide from lovelace_gen
  ([`0b5b37e`](https://github.com/RomRider/jinjaboard/commit/0b5b37e25825f2f99b6ba9d70dfa236202bbbcc3))

- Cleanup README
  ([`c6f8a2f`](https://github.com/RomRider/jinjaboard/commit/c6f8a2fd8f8dac1789db82551e0d3051a75bd094))

### Features

- Rename 'variables' to 'globals' in configuration and documentation
  ([`ce08052`](https://github.com/RomRider/jinjaboard/commit/ce08052d0e73d5cf0513a74c19e976811b539df6))


## v0.2.0 (2026-07-21)

### Bug Fixes

- Strip out comments while rendering jinja templates
  ([`8f4b25e`](https://github.com/RomRider/jinjaboard/commit/8f4b25e85f92f0118d8b99e8f03f5ddb472f8268))

### Features

- Update variables namespace (jjb.inc, jjb.globals)
  ([`e3b7762`](https://github.com/RomRider/jinjaboard/commit/e3b7762af6a23d0dc9a24e7fc4f8c9a0e336c2b7))


## v0.1.1 (2026-07-21)

### Bug Fixes

- HACS would download the source-tree instead of the zip release
  ([`00bca9b`](https://github.com/RomRider/jinjaboard/commit/00bca9bf9183b960aa7dbabcba5f74150359441a))


## v0.1.0 (2026-07-21)

- Initial Release
