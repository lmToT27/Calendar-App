{ config, pkgs, ... }:

let
  calPython = pkgs.python313.withPackages (ps: [
    ps.tkinter
    ps.customtkinter
    ps.pybind11
    ps.pytest
  ]);
  calLauncher = pkgs.writeShellApplication {
    name = "cal";
    runtimeInputs = [ calPython pkgs.libnotify ];
    text = ''
      cd "${config.home.homeDirectory}/Projects/Calendar-App"
      exec python -m cal "$@"
    '';
  };
in {
  home.packages = [
    calLauncher
    calPython
    pkgs.cmake
    pkgs.gcc
    pkgs.ninja
    pkgs.libnotify
  ];

  xdg.desktopEntries.cal = {
    name = "CAL";
    genericName = "Calendar";
    comment = "Lịch và nhắc việc offline, ưu tiên bàn phím";
    exec = "cal";
    terminal = false;
    categories = [ "Office" "Calendar" ];
    startupNotify = true;
  };

  # Không tự bật. Sau khi apply Home Manager, có thể dùng:
  # systemctl --user enable --now cal.service
  systemd.user.services.cal = {
    Unit = {
      Description = "CAL calendar and reminder service";
      After = [ "graphical-session.target" ];
    };
    Service = {
      ExecStart = "${calLauncher}/bin/cal";
      Restart = "on-failure";
    };
  };
}
