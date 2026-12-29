import pytest
from base_game_helpers import make_installation
from game_folder_helpers import make_game_folder

from autodrive_editor.settings.app_settings import AppSettings
from autodrive_editor.ui.dialogs.first_start_dialog import FirstStartDialog

pytestmark = pytest.mark.usefixtures("isolated_user_data")


def test_dialog_shows_detected_folders(qapp, tmp_path):
    settings = AppSettings()
    settings.set_game_folder(make_game_folder(tmp_path / "fs25"))
    settings.set_install_folder(make_installation(tmp_path / "install"))

    dialog = FirstStartDialog(settings)

    assert dialog.folders.game.status_label.text().startswith("✔")
    assert dialog.folders.installation.status_label.text().startswith("✔")


def test_finish_stores_folders(qapp, tmp_path):
    folder = make_game_folder(tmp_path / "fs25")
    dialog = FirstStartDialog(AppSettings())

    dialog.folders.game.path_input.setText(str(folder))
    dialog.accept()

    assert AppSettings().game_folder.path == folder


def test_skip_stores_nothing(qapp, tmp_path):
    dialog = FirstStartDialog(AppSettings())

    dialog.folders.game.path_input.setText(str(tmp_path))
    dialog.reject()

    assert AppSettings().game_folder is None


def test_update_check_is_off_and_can_be_turned_on(qapp):
    dialog = FirstStartDialog(AppSettings())
    assert not dialog.update_check_box.isChecked()

    dialog.update_check_box.setChecked(True)
    dialog.accept()

    assert AppSettings().check_updates


def test_skip_leaves_update_check_off(qapp):
    dialog = FirstStartDialog(AppSettings())

    dialog.update_check_box.setChecked(True)
    dialog.reject()

    assert not AppSettings().check_updates
