{ lib, kernel }:
kernel.stdenv.mkDerivation {
  pname = "thinkpad-ec";
  version = "0.2.0";
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [ ./Makefile ./thinkpad_ec_hwmon.c ./thinkpad_ec_accel.c ./cell-voltage.h ./t480-cells.h ./t480-pd.h ./profiles.h ./ec-profile.h ];
  };
  nativeBuildInputs = kernel.moduleBuildDependencies;
  hardeningDisable = [ "pic" ];
  dontPatchELF = true;
  makeFlags = kernel.commonMakeFlags ++ [
    "-C" "${kernel.dev}/lib/modules/${kernel.modDirVersion}/build"
    "M=$(PWD)"
    "INSTALL_MOD_PATH=$(out)"
    "INSTALL_MOD_DIR=extra"
    "DEPMOD=true"
  ];
  buildFlags = [ "modules" ];
  # Kbuild installs modules and generates certificates for nixpkgs' module tree.
  installTargets = [ "modules_install" ];
  meta.license = lib.licenses.wtfpl;
}
