# weompy RTP Streaming example with GUI

This example is made to show off some of the features for manipulating video of the device while also streaming the video over the network, only works with USB plugins.

## Windows setup

The following have to be installed [ffmpeg](https://ffmpeg.org/download.html) and [mediamtx](https://github.com/bluenviron/mediamtx/releases/tag/v1.12.3), make sure to select the appropriate binary.

Make sure to also install pip dependencies with the following command

`pip install -r requirements.txt`

### ffmpeg setup

Make sure to include the ffmpeg /bin folder in your `%PATH%`, or alternatively just put the contents of the `/bin` into the directory you are running this python script in.

### mediamtx setup

In order to be able to acquire and run the stream using ffplay, you must have an RTP server running that is able to process it, for that we will use mediamtx.
open powershell in the folder you have downloaded mediamtx in, for example `mediamtx_v1.12.3_windows_amd64`, then simply run `./mediamtx.exe`.

## Linux setup

Make sure you are in `dialout` group in Linux to be able to access the serial ports, you can add yourself by running this command and subsequently rebooting:

`sudo adduser $USER dialout`

After this make sure to reboot:

`reboot`

Make sure to install the following packages:

`sudo apt install ffmpeg python3 python3-pip libxcb-cursor0`

If you are on RaspberryPi install PyQt from apt like this:

`sudo apt install python3-pyqt5`

If you are on RaspberryPi, after you install PyQt from apt, you must also give the venv access to the installed package like this:

`python3 -m venv --system-site-packages venv`

Along that, make sure to install [mediamtx](https://github.com/bluenviron/mediamtx/releases/tag/v1.12.3), make sure to select the appropriate binary for your architecture, you can do so with a following command, make sure to extract the compressed data:

`wget https://github.com/bluenviron/mediamtx/releases/download/v1.12.3/mediamtx_v1.12.3_linux_amd64.tar.gz`

once you do this, please make sure the set the `QT_QPA_PLATFORM` to your desktop manager, set it to `wayland` if you are running on wayland for example.

`export QT_QPA_PLATFORM=wayland`

Make sure to also install pip dependencies with the following command

`pip install -r requirements.txt`


## Setting up RTSP Media Server

Make sure to have a mediamtx server, or a different RTSP server if you choose not to use this, running before you start the app! It is enough to simply run `.\mediamtx.exe` on windows or `.\mediamtx` if you are on linux. It is important to note that the RTSP Server, in this case mediamtx, is setup to listen on port `8554` for an incoming stream, if you want to change it, you must change both the url *and* the listening port on the RTSP server.

## GUI Features

### Camera Controls
- Lens range selection
- Enable/disable spatial median filter
- Time-domain averaging (OFF / 2 / 4 frames)
- Image equalization (Auto / Manual gain control)
- Fine-tune gain, plateau tail rejection, and clip limit

### NUC Configuration
- Choose between Adaptive or Periodic update mode
- Set update period and temperature threshold
- Manual offset trigger button

### RTSP Streaming via FFmpeg
- Customizable RTSP address
- Start / Stop streaming buttons
- Real-time framerate indicator
- Stream is piped directly into FFmpeg (no temporary files)

## Graphical User Interface

The GUI is built using [PyQt5](https://pypi.org/project/PyQt5/) and allows intuitive interaction with the device. Video is shown in a live QLabel widget, and all camera control is done using `weompy`.

## Connecting to RTSP stream
To connect to the running RTSP server you can use the following command:

`ffplay -fflags nobuffer -flags low_delay -framedrop rtsp://127.0.0.1:8554/livestream`