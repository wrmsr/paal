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
	movz	w3, #0
	mov	w2, #1
	movz	w1, #0
L4:
	cbz	w0, L8
	cbz	w2, L7
	add	w1, w1, #1
	movz	w2, #0
L7:
	add	w3, w3, w1
	b	L4
L8:
	ret
/* end function gcm_test2 */

