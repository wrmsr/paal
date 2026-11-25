.text
.balign 16
gcm_test:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	addw t2, a0, 1
	li t0, 0
.L1:
	addw t0, t0, t2
	slt t1, t0, 10
	bnez t1, .L1
	sllw a0, t0, 1
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type gcm_test, @function
.size gcm_test, .-gcm_test
/* end function gcm_test */

.text
.balign 16
gcm_test2:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t2, 0
	li t1, 1
	li t0, 0
.L4:
	beqz a0, .L8
	beqz t1, .L7
	addw t0, t0, 1
	li t1, 0
.L7:
	addw t2, t2, t0
	j .L4
.L8:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type gcm_test2, @function
.size gcm_test2, .-gcm_test2
/* end function gcm_test2 */

.section .note.GNU-stack,"",@progbits
