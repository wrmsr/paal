.text
.balign 4
_gcm_test:
	hint	#34
	add	w1, w0, #1
	movz	w0, #0
L1:
	add	w0, w0, w1
	cmp	w0, #10
	blt	L1
	lsl	w0, w0, #1
	ret
/* end function gcm_test */

.text
.balign 4
_gcm_test2:
	hint	#34
	movz	w2, #0
	mov	w3, #1
	movz	w1, #0
L4:
	cbz	w0, L6
	add	w4, w1, #1
	cmp	w3, #0
	csel	w1, w4, w1, ne
	csel	w3, wzr, w3, ne
	add	w2, w2, w1
	b	L4
L6:
	ret
/* end function gcm_test2 */

