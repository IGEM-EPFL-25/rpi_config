# Dockerfile (ROS 2 Humble + libcamera CSI support)
FROM ros:humble-perception

ENV DEBIAN_FRONTEND=noninteractive

# Core editors and camera tooling
RUN apt-get update && apt-get install -y --no-install-recommends \
    nano \
    # libcamera command-line tools (cam/qcam)
    libcamera-tools \
    # ROS 2 libcamera-based driver (supports Raspberry Pi/CSI)
    ros-${ROS_DISTRO}-camera-ros \
    # Common image transport plugins (compressed, theora, etc.)
    ros-${ROS_DISTRO}-image-transport-plugins \
    # Viewer for quick image checks
    ros-${ROS_DISTRO}-rqt-image-view \
    # Colcon extensions if you plan to build inside the container
    python3-colcon-common-extensions \
    && rm -rf /var/lib/apt/lists/*

# Optional: ffmpeg image transport (H.264/H.265) if needed
# RUN apt-get update && apt-get install -y --no-install-recommends \
#     ros-${ROS_DISTRO}-ffmpeg-image-transport && \
#     rm -rf /var/lib/apt/lists/*

# Default ROS env for interactive shells
RUN echo "source /opt/ros/${ROS_DISTRO}/setup.bash" >> /etc/bash.bashrc

# Workspace
WORKDIR /root/ws

# Keep container running for exec/launch
CMD ["bash","-lc","sleep infinity"]
