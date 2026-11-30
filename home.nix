{ config, pkgs, ... }:

let
  calPython = pkgs.python313.withPackages (ps: [
    ps.tkinter
    ps.customtkinter
    ps.pybind11
    ps.pytest
  ]);
  calXimFonts = "${pkgs.font-misc-misc}/share/fonts/X11/misc";
  calLauncher = pkgs.writeShellApplication {
    name = "cal";
    runtimeInputs = [ calPython pkgs.libnotify pkgs.xset ];
    text = ''
      # Tk uses X11 bitmap fonts to open Fcitx's XIM input context.
      if [[ -n "''${DISPLAY:-}" && "''${XMODIFIERS:-}" == "@im=fcitx" ]]; then
        case "$(xset q 2>/dev/null || true)" in
          *"${calXimFonts}"*) ;;
          *) xset fp+ "${calXimFonts}" || true ;;
        esac
      fi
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
