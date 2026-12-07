const photoDialog = document.querySelector('.product-photo-dialog');
const photoTrigger = document.querySelector('[data-photo-open]');

if (photoDialog && photoTrigger) {
    photoTrigger.addEventListener('click', () => photoDialog.showModal());
    photoDialog.querySelector('[data-photo-close]').addEventListener('click', () => photoDialog.close());
    photoDialog.addEventListener('click', (event) => {
        const bounds = photoDialog.getBoundingClientRect();
        if (event.clientX < bounds.left || event.clientX > bounds.right ||
            event.clientY < bounds.top || event.clientY > bounds.bottom) {
            photoDialog.close();
        }
    });
    photoDialog.addEventListener('close', () => photoTrigger.focus());
}
