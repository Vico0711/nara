use std::{
    env,
    fs,
    path::PathBuf,
};

fn session_token_path() -> Result<PathBuf, String> {
    let local_app_data = env::var_os("LOCALAPPDATA")
        .ok_or_else(|| {
            "No se encontró el directorio de datos locales.".to_string()
        })?;

    Ok(
        PathBuf::from(local_app_data)
            .join("NARA")
            .join("session.token"),
    )
}

#[tauri::command]
fn read_session_token() -> Result<String, String> {
    let token = fs::read_to_string(session_token_path()?)
        .map_err(|_| {
            "La sesión del núcleo todavía no está disponible.".to_string()
        })?;

    let token = token.trim();

    let valid_length = (32..=256).contains(&token.len());
    let valid_characters = token.chars().all(|character| {
        character.is_ascii_alphanumeric()
            || character == '-'
            || character == '_'
    });

    if !valid_length || !valid_characters {
        return Err(
            "La credencial local tiene un formato inválido.".to_string()
        );
    }

    Ok(token.to_string())
}

#[tauri::command]
fn close_desktop_window(
    window: tauri::WebviewWindow,
) -> Result<(), String> {
    window.destroy().map_err(|_| {
        "No fue posible cerrar la ventana de NARA."
            .to_string()
    })
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(
            tauri::generate_handler![
                read_session_token,
                close_desktop_window,
            ]
        )
        .run(tauri::generate_context!())
        .expect("error al ejecutar la aplicación NARA");
}